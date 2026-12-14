"""The model team: FPL's auto-sub and captaincy rules, free-transfer banking,
the deadline window, and real decisions that pass the independent rule checkers."""
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from model_team import (auto_subs, current_state, decide_gw, due, formation_ok, score_gw)

POS = {1: "GK", 2: "DEF", 3: "DEF", 4: "DEF", 5: "MID", 6: "MID", 7: "MID", 8: "MID", 9: "FWD", 10: "FWD",
       11: "FWD", 12: "GK", 13: "DEF", 14: "MID", 15: "FWD"}
XI = list(range(1, 12))          # 1 GK, 3 DEF, 4 MID, 3 FWD
BENCH = [12, 13, 14, 15]         # GK, then outfield in priority order
ALL = {p: 90 for p in POS}


def test_no_subs_when_everyone_plays():
    assert auto_subs(XI, BENCH, ALL, POS) == XI


def test_first_bench_player_who_played_comes_on():
    mins = ALL | {5: 0, 13: 0}               # a MID misses; bench DEF 13 didn't play either
    assert auto_subs(XI, BENCH, mins, POS)[XI.index(5)] == 14


def test_goalkeeper_only_replaced_by_goalkeeper():
    mins = ALL | {1: 0}
    assert auto_subs(XI, BENCH, mins, POS)[0] == 12
    assert auto_subs(XI, BENCH, mins | {12: 0}, POS)[0] == 1     # no keeper on: stays, scores 0


def test_sub_that_breaks_the_formation_is_skipped():
    mins = ALL | {2: 0}                      # a DEF misses: only 3 DEF, so the sub must be a DEF
    xi = auto_subs(XI, BENCH, mins, POS)
    assert xi[XI.index(2)] == 13 and formation_ok(xi, POS)
    mins = ALL | {2: 0, 13: 0}               # no DEF on the bench played: he stays out
    assert auto_subs(XI, BENCH, mins, POS)[XI.index(2)] == 2


def test_captain_doubles_and_vice_takes_over():
    d = {"starters": XI, "bench": BENCH, "captain": 9, "vice_captain": 5, "hits": 1}
    pts = {p: 2 for p in POS} | {9: 10, 5: 6}
    full = sum(pts[p] for p in XI)
    assert score_gw(d, pts, ALL, POS)["points"] == full + 10 - 4
    mins = ALL | {9: 0}                      # captain out: first bench outfielder (DEF 13) on, vice doubles
    pts[13] = 3
    s = score_gw(d, pts, mins, POS)
    assert s["captain_played"] == 5 and 13 in s["xi_final"] and 9 not in s["xi_final"]
    assert s["points"] == full - pts[9] + pts[13] + 6 - 4


def test_free_transfers_bank_up_to_five():
    base = {"purchase_price": {"1": 45}, "bank": 5, "hits": 0}
    assert current_state({15: base | {"wildcard": True, "buys": list(range(15)), "free_transfers": 0}})[
        "free_transfers"] == 1
    roll = base | {"wildcard": False, "buys": [], "free_transfers": 1}
    assert current_state({16: roll})["free_transfers"] == 2
    assert current_state({16: roll | {"free_transfers": 5}})["free_transfers"] == 5
    used = base | {"wildcard": False, "buys": [7, 8, 9], "hits": 1, "free_transfers": 2}
    assert current_state({16: used})["free_transfers"] == 1


def test_decision_window():
    deadline = datetime(2026, 12, 12, 13, 30, tzinfo=timezone.utc)
    assert not due(deadline - timedelta(hours=60), deadline)
    assert due(deadline - timedelta(hours=30), deadline)
    assert due(deadline - timedelta(hours=1), deadline)
    assert not due(deadline + timedelta(minutes=1), deadline)


@pytest.mark.skipif(not Path("data/processed/xp_components.parquet").exists(), reason="needs built data")
def test_real_decisions_are_legal():
    """The first week (a wildcard) and the week after (transfers from that state) on real data.
    decide_gw raises if either independent checker finds a broken rule."""
    from wildcard import load_inputs
    players, xp = load_inputs(Path("data/processed"))
    gw, now = int(xp.columns[0]), datetime.now(timezone.utc)
    first = decide_gw(gw, {}, players, xp, now, now)
    assert len(first["squad"]) == 15 and first["bank"] >= 0 and len(first["starters"]) == 11
    assert first["captain"] in first["starters"] and first["vice_captain"] in first["starters"]
    assert first["bench"][0] in players.index and players.at[first["bench"][0], "position"] == "GK"
    second = decide_gw(gw + 1, {gw: first}, players, xp, now, now)
    assert second["free_transfers"] == 1
    assert len(second["buys"]) == len(second["sells"]) and second["bank"] >= 0
    # The reasons the website replays are saved with every decision.
    for d in (first, second):
        assert set(d["xp_horizon"]) >= {str(p) for p in d["squad"] + d["sells"]}
        assert d["captain_options"][0][0] == d["captain"]
        assert [o[1] for o in d["captain_options"]] == sorted((o[1] for o in d["captain_options"]), reverse=True)
    assert len(first["plan_ahead"]) == len(first["horizon_gws"]) - 1


@pytest.mark.skipif(not Path("data/processed/xp_components.parquet").exists(), reason="needs built data")
def test_planning_ahead_never_loses_to_a_fixed_squad():
    """The first-week plan (wildcard + planned transfers after it) can always fall back
    to holding the fixed wildcard squad, so on the same pool it must score at least as well."""
    from planner import (candidate_pool, check_transfer_plan, no_transfers, plan_transfers,
                         score_transfer_plan)
    from wildcard import load_inputs, solve_wildcard
    players, xp = load_inputs(Path("data/processed"))
    fixed = solve_wildcard(players, xp, budget=1000)
    pool = candidate_pool(players, xp, {p: int(players.at[p, "price"]) for p in fixed.squad})
    ahead = plan_transfers({}, 1000, 0, pool, xp.loc[pool.index], wildcard_first=True)[0]
    assert check_transfer_plan(ahead, {}, 1000, 0, pool, list(xp.columns), wildcard_first=True) == []
    owned = {p: int(players.at[p, "price"]) for p in fixed.squad}
    hold = no_transfers(owned, 1000 - sum(owned.values()), 1, pool, xp.loc[pool.index])
    assert score_transfer_plan(ahead, xp.loc[pool.index]) >= score_transfer_plan(hold, xp.loc[pool.index]) - 1e-6
    assert ahead.free_transfers[xp.columns[1]] == 1          # normal rules from the week after


def _first_xp_gw() -> int:
    """The gameweek the real xp table starts at. It moves on every week, so the
    tests below use it instead of a fixed number (a fixed GW15 broke once GW15 had passed)."""
    import pandas as pd
    return int(pd.read_parquet("data/processed/xp_components.parquet", columns=["gw"])["gw"].min())


def _fake_snapshot(raw_daily: Path, deadlines: dict[int, datetime]) -> None:
    import gzip
    import json
    snap = raw_daily / "2026-12-10T00-00-00Z"
    snap.mkdir(parents=True)
    events = [{"id": gw, "deadline_time": d.isoformat(), "finished": False, "average_entry_score": 0,
               "highest_score": None} for gw, d in deadlines.items()]
    with gzip.open(snap / "bootstrap-static.json.gz", "wt") as f:
        json.dump({"events": events}, f)


@pytest.mark.skipif(not Path("data/processed/xp_components.parquet").exists(), reason="needs built data")
def test_redecide_only_rewrites_the_next_gameweek_and_says_why(tmp_path):
    """A decision is never overwritten by the normal run; --redecide re-runs the
    algorithm for the next gameweek only, and records the first version's time and the reason."""
    import json
    from model_team import decide
    now = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
    raw, mdir = tmp_path / "daily", tmp_path / "model_team"
    gw = _first_xp_gw()
    _fake_snapshot(raw, {gw: now + timedelta(hours=30), gw + 1: now + timedelta(days=7)})
    path = decide(now=now, model_dir=mdir, raw_daily=raw)
    first = json.loads(path.read_text())
    assert decide(now=now + timedelta(hours=1), model_dir=mdir, raw_daily=raw) is None     # never overwrites
    again = decide(now=now + timedelta(hours=1), model_dir=mdir, raw_daily=raw, redecide="new optimizer")
    assert again == path
    revised = json.loads(path.read_text())["revised"]
    assert revised == {"first_decided_at": first["decided_at"], "reason": "new optimizer"}
    # After this gameweek's deadline the next one is due, so this one can't be touched any more.
    later = now + timedelta(hours=31)
    assert decide(now=later, model_dir=mdir, raw_daily=raw, redecide="x") != path


@pytest.mark.skipif(not Path("data/processed/xp_components.parquet").exists(), reason="needs built data")
def test_early_pick_then_one_final_decision_with_team_news(tmp_path):
    """48 h before: an early pick. 1-4 h before: re-made once as final, saying why.
    Later runs in the window don't touch it again."""
    import json
    from model_team import decide
    deadline = datetime(2026, 12, 12, 13, 30, tzinfo=timezone.utc)
    raw, mdir = tmp_path / "daily", tmp_path / "model_team"
    gw = _first_xp_gw()
    _fake_snapshot(raw, {gw: deadline, gw + 1: deadline + timedelta(days=7)})
    path = decide(now=deadline - timedelta(hours=30), model_dir=mdir, raw_daily=raw)
    assert json.loads(path.read_text())["stage"] == "early"
    assert decide(now=deadline - timedelta(hours=10), model_dir=mdir, raw_daily=raw) is None
    assert decide(now=deadline - timedelta(hours=3), model_dir=mdir, raw_daily=raw) == path
    final = json.loads(path.read_text())
    assert final["stage"] == "final" and "latest team news" in final["revised"]["reason"]
    assert decide(now=deadline - timedelta(hours=2), model_dir=mdir, raw_daily=raw) is None
