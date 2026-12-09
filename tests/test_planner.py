"""Transfer planner on a hand-built pool of 26 players (same pool as test_wildcard).

You own the 15-man HAND_SQUAD. Owned players score 2 a week, everyone else 1,
so by default the right answer is "no transfers". Each test then makes one
outside player clearly better and checks the planner reacts the way a careful
human would. Every plan must also pass check_transfer_plan, which replays the
rules in plain Python.
"""
import pandas as pd
import pytest

from planner import (check_transfer_plan, no_transfers, plan_transfers, score_transfer_plan)

GWS = [10, 11, 12]
POSITIONS = ["GK"] * 4 + ["DEF"] * 8 + ["MID"] * 8 + ["FWD"] * 6
HAND_SQUAD = [1, 2, 5, 6, 7, 8, 9, 13, 14, 15, 16, 17, 21, 22, 23]
MID_STAR, FWD_STAR = 18, 24            # not owned; clubs 2 and 8 have room for them


@pytest.fixture
def players():
    codes = list(range(1, len(POSITIONS) + 1))
    return pd.DataFrame({"position": POSITIONS, "team_code": [(c - 1) % 8 + 1 for c in codes],
                         "price": 45, "web_name": [f"p{c}" for c in codes]},
                        index=pd.Index(codes, name="player_code"))


@pytest.fixture
def xp(players):
    owned = players.index.isin(HAND_SQUAD)
    return pd.DataFrame({gw: [2.0 if o else 1.0 for o in owned] for gw in GWS}, index=players.index)


OWNED = {p: 45 for p in HAND_SQUAD}


def run(players, xp, owned=OWNED, bank=0, ft=1, **kwargs):
    plans = plan_transfers(owned, bank, ft, players, xp, **kwargs)
    for plan in plans:
        assert check_transfer_plan(plan, owned, bank, ft, players, GWS,
                                   max_hits=kwargs.get("max_hits")) == []
    return plans


def test_keeps_the_squad_when_nothing_is_better(players, xp):
    plan, = run(players, xp)
    assert all(plan.buys[gw] == [] for gw in GWS)
    base = no_transfers(OWNED, 0, 1, players, xp)
    assert score_transfer_plan(plan, xp) == pytest.approx(score_transfer_plan(base, xp))


def test_buys_an_obvious_upgrade_with_the_free_transfer(players, xp):
    xp.loc[MID_STAR] = 10.0
    plan, = run(players, xp)
    assert plan.buys[10] == [MID_STAR]
    assert players.at[plan.sells[10][0], "position"] == "MID"
    assert sum(plan.hits.values()) == 0
    assert all(plan.captain[gw] == MID_STAR for gw in GWS)


def test_small_upgrade_waits_for_next_weeks_free_transfer(players, xp):
    """+1 a week is not worth -4: buy the star now, the small upgrade next week, free."""
    xp.loc[MID_STAR] = 10.0
    xp.loc[FWD_STAR] = 3.0
    plan, = run(players, xp)
    assert plan.buys[10] == [MID_STAR] and plan.buys[11] == [FWD_STAR]
    assert sum(plan.hits.values()) == 0


def test_big_upgrade_is_worth_a_hit(players, xp):
    """+5 a week from this week: paying 4 now beats waiting a week for free."""
    xp.loc[MID_STAR] = 10.0
    xp.loc[FWD_STAR] = 7.0
    plan, = run(players, xp)
    assert sorted(plan.buys[10]) == [MID_STAR, FWD_STAR] and plan.hits[10] == 1
    plan, = run(players, xp, max_hits=0)
    assert plan.hits == {gw: 0 for gw in GWS}


def test_rolls_a_transfer_to_make_two_next_week(players, xp):
    xp.loc[[MID_STAR, FWD_STAR], [11, 12]] = 10.0
    plan, = run(players, xp)
    assert plan.buys[10] == []
    assert sorted(plan.buys[11]) == [MID_STAR, FWD_STAR]
    assert plan.free_transfers[11] == 2 and sum(plan.hits.values()) == 0


def test_free_transfers_bank_up_to_five(players, xp):
    plan, = run(players, xp, ft=5)
    assert plan.free_transfers == {gw: 5 for gw in GWS}


def test_budget_uses_selling_price_not_current_price(players, xp):
    """Your MIDs are worth 45 now but sell for 44 (bought lower, half the rise
    kept). With £0.0m in the bank a 45 player is out of reach."""
    xp.loc[MID_STAR] = 10.0
    owned = {p: 44 for p in HAND_SQUAD}
    plan, = run(players, xp, owned=owned, bank=0)
    assert MID_STAR not in plan.squads[12]
    plan, = run(players, xp, owned=owned, bank=1)
    assert plan.buys[10] == [MID_STAR] and plan.bank[10] == 0


def test_lock_and_ban(players, xp):
    xp.loc[MID_STAR] = 10.0
    plan, = run(players, xp, ban=(MID_STAR,))
    assert MID_STAR not in plan.squads[12]
    mids = [p for p in HAND_SQUAD if players.at[p, "position"] == "MID"]
    xp.loc[mids[1:]] = 5.0                        # every owned MID but one is good...
    plan, = run(players, xp, lock=(mids[0],))     # ...and the weak one is locked in
    assert all(mids[0] in plan.squads[gw] for gw in GWS)


def test_club_limit_forces_a_second_transfer(players, xp):
    """You already own 3 from club 1 (players 1, 9, 17). FWD 25 is a club-1 star:
    swapping him for a FWD would make 4, so one club-1 player has to go too."""
    star = 25
    assert players.at[star, "team_code"] == 1
    assert (players.loc[HAND_SQUAD, "team_code"] == 1).sum() == 3
    xp.loc[star] = 12.0
    plan, = run(players, xp, ft=2)
    assert star in plan.buys[10]
    assert {1, 9, 17} & set(plan.sells[10])
    assert len(plan.buys[10]) == 2 and plan.hits[10] == 0


def test_options_differ_this_week_and_get_worse(players, xp):
    xp.loc[MID_STAR] = 10.0
    xp.loc[FWD_STAR] = 6.0
    plans = run(players, xp, n_options=3)
    assert len(plans) == 3
    moves = [(tuple(p.buys[10]), tuple(p.sells[10])) for p in plans]
    assert len(set(moves)) == 3
    scores = [score_transfer_plan(p, xp) for p in plans]
    assert scores == sorted(scores, reverse=True)


# --- the checker catches broken plans -----------------------------------------------

@pytest.fixture
def good_plan(players, xp):
    xp.loc[MID_STAR] = 10.0
    return run(players, xp)[0]


def _hit_not_paid(plan):
    plan.buys[10].append(FWD_STAR); plan.sells[10].append(23)
    plan.squads[10] = sorted(set(plan.squads[10]) - {23} | {FWD_STAR})

def _overspend(plan):
    plan.bank[10] = -1

def _squad_drifts(plan):
    plan.squads[11] = sorted(set(plan.squads[11]) - {1} | {3})

def _wrong_free_transfers(plan):
    plan.free_transfers[11] = 3


@pytest.mark.parametrize("break_it", [_hit_not_paid, _overspend, _squad_drifts, _wrong_free_transfers])
def test_checker_catches_each_rule(players, good_plan, break_it):
    break_it(good_plan)
    assert check_transfer_plan(good_plan, OWNED, 0, 1, players, GWS), f"{break_it.__name__} not caught"
