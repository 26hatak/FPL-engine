"""The Picks page's groups (src/picks.py) on eight made-up midfielders, small
enough to check every number by hand.

    code name      £m  owned status  xP/GW  P(plays)  club difficulty
    1    Template 10.0  50    a       5.0    1.0       2
    2    Faded     7.0  25    a       2.0    1.0       4
    3    Gem       7.5   3    a       4.0    1.0       5
    4    Fodder    4.5   1    a       0.5    1.0       2
    5    Crocked   8.0   6    d       2.5    0.5       5
    6    Rotation  6.0   8    a       1.8    0.6       5
    7    Injured   9.0  20    i       0.0    0.0       4
    8    Bench     5.0   4    a       0.3    0.1       4

Each plays club 99 at home in every GW 15-20; club 99's difficulty is 3.
"""
import pandas as pd
import pytest

import picks

SEASON = "2026-27"
PLAYERS = {  # code: (name, price £m, owned %, status, xp per GW, p_play, difficulty)
    1: ("Template", 10.0, 50.0, "a", 5.0, 1.0, 2),
    2: ("Faded", 7.0, 25.0, "a", 2.0, 1.0, 4),
    3: ("Gem", 7.5, 3.0, "a", 4.0, 1.0, 5),
    4: ("Fodder", 4.5, 1.0, "a", 0.5, 1.0, 2),
    5: ("Crocked", 8.0, 6.0, "d", 2.5, 0.5, 5),
    6: ("Rotation", 6.0, 8.0, "a", 1.8, 0.6, 5),
    7: ("Injured", 9.0, 20.0, "i", 0.0, 0.0, 4),
    8: ("Bench", 5.0, 4.0, "a", 0.3, 0.1, 4),
}
GWS = range(15, 21)


def inputs():
    xpc = pd.DataFrame([dict(season=SEASON, player_code=c, gw=gw, team_code=c * 10, position="MID",
                             xp=v[4], p_play=v[5], opponent=[99], home=[True])
                        for c, v in PLAYERS.items() for gw in GWS])
    players = pd.DataFrame({"season": SEASON, "player_code": list(PLAYERS),
                            "web_name": [v[0] for v in PLAYERS.values()]})
    teams = pd.DataFrame({"season": SEASON, "team_code": [c * 10 for c in PLAYERS] + [99],
                          "team_short": [f"T{c}" for c in PLAYERS] + ["OPP"]})
    prices = pd.DataFrame({"player_code": list(PLAYERS),
                           "now_cost": [int(v[1] * 10) for v in PLAYERS.values()],
                           "selected_by_percent": [v[2] for v in PLAYERS.values()],
                           "status": [v[3] for v in PLAYERS.values()],
                           "news": ["Knock - 75% chance of playing" if v[3] == "d" else
                                    "Out for a month" if v[3] == "i" else "" for v in PLAYERS.values()]})
    fixtures = pd.DataFrame([dict(season=SEASON, gw=gw, team_h_code=c * 10, team_a_code=99,
                                  team_h_difficulty=v[6], team_a_difficulty=3)
                             for c, v in PLAYERS.items() for gw in GWS])
    return xpc, players, teams, prices, fixtures


@pytest.fixture
def tbl():
    return picks.picks_table(*inputs())


def test_points_if_he_plays_divides_by_the_chance_he_plays(tbl):
    assert tbl.at[5, "xp6"] == pytest.approx(15.0)               # 2.5 x 6
    assert tbl.at[5, "xp6_if_plays"] == pytest.approx(30.0)      # (2.5 / 0.5) x 6
    assert tbl.at[6, "xp6_if_plays"] == pytest.approx(18.0)      # (1.8 / 0.6) x 6
    assert tbl.at[7, "xp6_if_plays"] == 0.0                      # never plays: no division by zero
    assert tbl.at[5, "p_play"] == 0.5


def test_fixture_runs_and_the_easiest_clubs(tbl):
    xpc, *_, fixtures = inputs()
    runs = picks.fixture_runs(fixtures, SEASON, 15)
    assert runs[10] == 2 and runs[30] == 5 and runs[99] == 3
    # Difficulty 2 (clubs of 1, 4) ranks 1st, 99 is 3rd, the 4s (2, 7, 8) tie 4th: 6 clubs in the top 5.
    assert set(tbl.index[tbl["easy_run"]]) == {1, 4, 2, 7, 8}
    assert tbl.at[1, "fdr6"] == 2


def test_popular_is_most_owned_and_flags_overrated(tbl):
    groups = picks.all_groups(tbl)
    pop = groups["popular"]
    assert list(pop.index[:3]) == [1, 2, 7]                      # 50%, 25%, 20%: injured stays in
    assert list(pop.index[pop["overrated"]]) == [2]


def test_underrated_needs_low_ownership_and_a_top_quarter_xp(tbl):
    # MID xP over 6 GWs: 0, 1.8, 3, 10.8, 12, 15, 24, 30. Top quarter starts at
    # 15 + 0.25 x (24 - 15) = 17.25, so only Template (50% owned) and Gem (3%) clear it.
    under = picks.underrated(tbl)
    assert list(under.index) == [3]
    assert under.at[3, "xp6_per_m"] == pytest.approx(24 / 7.5)


def test_overrated_names_a_similar_priced_alternative(tbl):
    over = picks.overrated(tbl)
    assert list(over.index) == [2]                               # Template is beaten by nobody at <= £10.5m
    assert over.at[2, "alt_name"] == "Gem"
    assert over.at[2, "gap"] == pytest.approx(24 - 12)
    assert over.at[2, "alt_price"] == 7.5


def test_overrated_never_suggests_an_unavailable_alternative(tbl):
    tbl.loc[3, "status"] = "i"                                   # Gem injured: next best is Rotation (10.8 < 12)
    assert picks.overrated(tbl).empty


def test_take_the_risk_ranks_by_points_if_he_plays(tbl):
    risk = picks.take_the_risk(tbl, exclude=[3])
    # Gem excluded (underrated), Bench below a 25% chance, Template/Faded/Injured too owned.
    assert list(risk.index) == [5, 6, 4]
    assert risk.at[5, "why"] == "Doubtful: Knock - 75% chance of playing"
    assert risk.at[6, "why"] == "May not play (60% chance)"
    assert risk.at[4, "why"] == "Easy fixtures"


def test_risk_reason_falls_back_to_differential():
    p = pd.Series({"status": "a", "news": "", "p_play": 0.95, "easy_run": False, "owned": 2.34})
    assert picks.risk_reasons(p) == "Differential (2.3% owned)"


def test_groups_dont_repeat_underrated_players(tbl):
    groups = picks.all_groups(tbl)
    assert not set(groups["underrated"].index) & set(groups["risk"].index)


def test_position_filter_applies_after_the_rules(tbl):
    """Filtering to FWD leaves the MID-only table empty, and the MID quantile
    (the underrated bar) is the same as without a filter."""
    assert all(g.empty for g in picks.all_groups(tbl, positions=["FWD"]).values())
    assert list(picks.all_groups(tbl, positions=["MID"])["underrated"].index) == [3]
    assert len(picks.all_groups(tbl, n=2)["popular"]) == 2
