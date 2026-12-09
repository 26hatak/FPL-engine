"""Checks against the real data. Skipped where the needed files don't exist yet."""
import gzip
import json
from pathlib import Path

import pandas as pd
import pytest

from build_player_match import CURRENT_SEASON, approx_deadlines, current_deadlines

RAW = Path("data/raw")
PROCESSED = Path("data/processed")
needs_processed = pytest.mark.skipif(
    not (PROCESSED / "player_match.parquet").exists(),
    reason="run python src/build_player_match.py first")


def load_json(path):
    with gzip.open(path, "rt") as f:
        return json.load(f)


def test_approx_deadline_rule_matches_real_deadlines():
    """'Deadline = first kickoff - 90 min' must hold this season, where we know
    the real deadlines, before we trust it for past seasons."""
    latest = sorted((RAW / "daily").iterdir())[-1]
    fixtures = pd.DataFrame(load_json(latest / "fixtures.json.gz")).dropna(subset=["event"])
    events = pd.DataFrame(load_json(latest / "bootstrap-static.json.gz")["events"])
    finished = events.loc[events["finished"], "id"]

    real = current_deadlines().set_index("gw")["deadline_time"].loc[finished]
    approx = approx_deadlines(fixtures, CURRENT_SEASON).set_index("gw")["deadline_time"].loc[finished]
    assert (real == approx).all(), (approx - real)[real != approx]


@needs_processed
def test_every_match_has_codes_and_position():
    pm = pd.read_parquet(PROCESSED / "player_match.parquet")
    for col in ["player_code", "team_code", "opponent_code", "position"]:
        assert pm[col].notna().all(), col
    assert set(pm["position"]) == {"GK", "DEF", "MID", "FWD"}


@needs_processed
def test_one_row_per_player_per_match():
    """A repeated row would count a match twice in player_gw (vaastav 2025-26
    had 10 exact copies until build_player_match dropped them)."""
    pm = pd.read_parquet(PROCESSED / "player_match.parquet")
    dup = pm.duplicated(["season", "player_code", "fixture"], keep=False)
    assert not dup.any(), pm.loc[dup, ["season", "player_code", "fixture", "gw"]].head(10)


def live_points():
    """FPL's official points per player per finished GW, from event/live."""
    return pd.DataFrame(
        [{"element": e["id"], "gw": int(p.name[2:4]), "total_points": e["stats"]["total_points"]}
         for p in sorted((RAW / "gameweeks").glob("gw*_live.json.gz"))
         for e in load_json(p)["elements"]]
    ).set_index(["element", "gw"])["total_points"]


def current_player_match():
    pm = pd.read_parquet(PROCESSED / "player_match.parquet")
    return pm[pm["season"] == CURRENT_SEASON]


@needs_processed
def test_current_season_points_match_live():
    """player_match is built from element_summary; event/live is FPL's official
    per-GW total. Wherever both have a GW, summed points must agree exactly."""
    ours = current_player_match().groupby(["element", "gw"])["total_points"].sum()
    live = live_points()
    shared_gws = set(ours.index.get_level_values("gw")) & set(live.index.get_level_values("gw"))
    assert shared_gws

    joined = pd.concat([ours.rename("ours"), live.rename("live")], axis=1)
    joined = joined[joined.index.get_level_values("gw").isin(shared_gws)]
    assert joined.notna().all().all(), "players missing on one side"
    assert (joined["ours"] == joined["live"]).all()


@needs_processed
def test_player_match_covers_every_finished_gw():
    """The daily job saves gwNN_live as each GW finishes and re-downloads
    element_summary in the same run. Fails if that refresh didn't happen."""
    ours = set(current_player_match()["gw"])
    live = set(live_points().index.get_level_values("gw"))
    missing = sorted(live - ours)
    assert not missing, (f"player_match lacks GW {missing}: the history refresh "
                         "didn't run. Run `python src/snapshot.py --backfill`, then rebuild")


needs_player_gw = pytest.mark.skipif(
    not (PROCESSED / "player_gw.parquet").exists(),
    reason="run python src/build_all.py first")


@needs_player_gw
def test_snapshots_are_from_before_each_deadline():
    """The as-of join's guarantee, checked on the real table: no snapshot used
    for a gameweek was taken at or after that gameweek's deadline."""
    gw = pd.read_parquet(PROCESSED / "player_gw.parquet")
    used = gw[gw["snap_time"].notna()]
    assert len(used) > 0
    assert (used["snap_time"] < used["deadline_time"]).all()


needs_fixtures = pytest.mark.skipif(
    not (PROCESSED / "fixtures.parquet").exists(),
    reason="run python src/build_all.py first")


@needs_fixtures
def test_fixtures_complete_and_mapped():
    """380 matches a season, each once, every team mapped to its stable code,
    and the current season still holds its future (unplayed) matches."""
    fx = pd.read_parquet(PROCESSED / "fixtures.parquet")
    assert (fx.groupby("season").size() == 380).all()
    assert not fx.duplicated(["season", "fixture"]).any()
    assert fx[["team_h_code", "team_a_code"]].notna().all().all()
    current = fx[fx["season"] == CURRENT_SEASON]
    assert (~current["finished"]).any(), "no future fixtures left to predict"
    assert current.loc[current["finished"], "team_h_score"].notna().all()


@needs_fixtures
def test_every_played_match_is_a_known_fixture():
    pm = pd.read_parquet(PROCESSED / "player_match.parquet")
    fx = pd.read_parquet(PROCESSED / "fixtures.parquet")
    known = set(zip(fx["season"], fx["fixture"]))
    assert set(zip(pm["season"], pm["fixture"])) <= known


@needs_fixtures
def test_players_lookup_covers_player_gw():
    players = pd.read_parquet(PROCESSED / "players.parquet")
    gw = pd.read_parquet(PROCESSED / "player_gw.parquet")
    assert not players.duplicated(["season", "player_code"]).any()
    assert set(zip(gw["season"], gw["player_code"])) <= set(zip(players["season"], players["player_code"]))


@needs_player_gw
def test_fpl_xp_unrecorded_gameweeks_are_nan_not_zero():
    """vaastav wrote xP = 0 for every player in gameweeks it didn't capture.
    Such a gameweek must be NaN, or a baseline evaluation reads it as 'FPL
    predicted 0 points for everyone'."""
    gw = pd.read_parquet(PROCESSED / "player_gw.parquet")
    past = gw[gw["season"] != CURRENT_SEASON]
    all_zero = past.groupby(["season", "gw"])["fpl_xp"].apply(lambda x: x.notna().any() and (x.fillna(0) == 0).all())
    assert not all_zero.any(), all_zero[all_zero].index.tolist()


needs_xp = pytest.mark.skipif(
    not (PROCESSED / "xp.parquet").exists(),
    reason="run python src/build_all.py first")


@needs_xp
def test_xp_covers_every_player_for_the_next_gameweeks():
    """One row per current player per gameweek, starting at the first deadline
    after the snapshot it was made from, and no missing predictions (the
    optimizer would silently drop a NaN player)."""
    xp = pd.read_parquet(PROCESSED / "xp.parquet")
    players = pd.read_parquet(PROCESSED / "players.parquet")
    gameweeks = pd.read_parquet(PROCESSED / "gameweeks.parquet")
    current = players[players["season"] == CURRENT_SEASON]

    assert not xp.duplicated(["player_code", "gw"]).any()
    assert set(xp["player_code"]) == set(current["player_code"])
    assert xp[["xp", "availability", "pts_per_match"]].notna().all().all()
    assert xp["availability"].between(0, 1).all()

    deadlines = gameweeks[gameweeks["season"] == CURRENT_SEASON].set_index("gw")["deadline_time"]
    first_gw = xp["gw"].min()
    as_of = xp["as_of"].iloc[0]
    assert deadlines[first_gw] > as_of                            # predicts the NEXT deadline...
    assert first_gw == 1 or deadlines[first_gw - 1] <= as_of      # ...not one further on


@needs_xp
def test_wildcard_inputs_are_complete():
    """Every buyable player has a price and 6 xp values, and each position has
    enough players to fill a squad. A NaN would silently drop a player."""
    from wildcard import SQUAD, load_inputs
    players, xp_wide = load_inputs(PROCESSED)
    assert players[["team_code", "position", "price"]].notna().all().all()
    assert players["price"].between(35, 160).all()              # tenths of £m
    assert xp_wide.notna().all().all() and list(xp_wide.index) == list(players.index)
    for pos, n in SQUAD.items():
        assert (players["position"] == pos).sum() >= n


@needs_xp
def test_wildcard_on_real_data_is_legal():
    from wildcard import check_plan, load_inputs, solve_wildcard
    players, xp_wide = load_inputs(PROCESSED)
    try:
        plan = solve_wildcard(players, xp_wide)
    except NotImplementedError:
        pytest.skip("solve_wildcard not written yet")
    assert check_plan(plan, players, list(xp_wide.columns)) == []


@needs_xp
def test_planner_on_real_data_is_legal():
    """Start from the wildcard squad as if you owned it (selling price = price,
    £0.0m in the bank, 1 free transfer): every option must pass the replay checker."""
    from planner import candidate_pool, check_transfer_plan, plan_transfers
    from wildcard import load_inputs, solve_wildcard
    players, xp_wide = load_inputs(PROCESSED)
    xp_wide = xp_wide.iloc[:, :4]
    owned = {p: int(players.at[p, "price"]) for p in solve_wildcard(players, xp_wide).squad}
    pool = candidate_pool(players, xp_wide, owned)
    for plan in plan_transfers(owned, 0, 1, pool, xp_wide.loc[pool.index], n_options=2):
        assert check_transfer_plan(plan, owned, 0, 1, pool, list(xp_wide.columns)) == []


@needs_xp
def test_app_loaders_work_from_published_tables_alone(tmp_path, monkeypatch):
    """What the hosted app will do: no data/processed/, only the release.
    Publish the real tables, serve them from a folder, and check the wildcard
    and team-sync loaders give exactly what they give locally."""
    import app_data
    import fpl_sync
    import wildcard
    from publish import publish

    out = tmp_path / "publish"
    publish(PROCESSED, out, sha="test")
    monkeypatch.setattr(app_data, "_download",
                        lambda url: (out / url.rsplit("/", 1)[1]).read_bytes())
    empty = tmp_path / "no_processed"

    for got, want in zip(wildcard.load_inputs(empty), wildcard.load_inputs(PROCESSED)):
        pd.testing.assert_frame_equal(got, want, check_dtype=False)
    hosted, local = fpl_sync.load_tables(empty), fpl_sync.load_tables(PROCESSED)
    for name in local:
        pd.testing.assert_frame_equal(hosted[name], local[name], check_dtype=False)
