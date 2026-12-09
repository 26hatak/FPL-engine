"""Wildcard optimizer: the best 15-man squad for the next 6 gameweeks (MILP).

Run from the project root: python src/wildcard.py [--xp xp]

Stage 2. Reads xP (v1 xp_components by default; v0 xp with --xp xp) and today's prices,
then picks the squad, each gameweek's starting XI and captain that maximize

    sum over t of  delta^(t-1) * sum over i of  xp[i,t] * (s[i,t] + c[i,t] + eps * (x[i] - s[i,t]))

    x[i]   = 1 if player i is in the squad              (binary)
    s[i,t] = 1 if player i starts in gameweek t          (binary)
    c[i,t] = 1 if player i is captain in gameweek t      (binary)
    delta  = discount per gameweek ahead (later weeks are less certain:
             within-position Spearman falls 0.746 -> 0.639 from 1 to 6 GWs ahead)
    eps    = weight of bench points (a bench player only scores if a starter drops out)

add_lineups (the XI and captain each week) is shared with src/planner.py, the
transfer planner, which is this same problem with a squad that may change
from one gameweek to the next.

xp is the optimizer's INPUT. A squad is judged on the points it actually goes on
to score (Phase 4), never on its own xp: that's circular and biased upward
(the optimizer's curse, INTERVIEW.md section 6).
"""
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import pulp

from app_data import load_table

PROCESSED = Path("data/processed")

BUDGET = 1000          # tenths of £m: £100.0m, a fresh wildcard squad
SQUAD = {"GK": 2, "DEF": 5, "MID": 5, "FWD": 3}
MAX_PER_CLUB = 3
XI_SIZE = 11
XI_LIMITS = {"GK": (1, 1), "DEF": (3, 5), "MID": (2, 5), "FWD": (1, 3)}   # (min, max) starters
DELTA = 0.9
BENCH_WEIGHT = 0.1


@dataclass
class Plan:
    """What the optimizer returns. Gameweeks are the columns of xp_wide."""
    squad: list[int]                 # 15 player_codes
    starters: dict[int, list[int]]   # gw -> 11 player_codes
    captain: dict[int, int]          # gw -> player_code (one of that gw's starters)


def load_inputs(processed: Path = PROCESSED, source: str = "xp_components") -> tuple[pd.DataFrame, pd.DataFrame]:
    """players: one row per buyable player, indexed by player_code, with
    web_name, team_code, position, price (tenths of £m, from the latest snapshot).
    xp_wide: index player_code, one column per gameweek, values = xp.

    Only players in both xp and the latest snapshot are kept: a player with no
    price can't be bought, and one with no xp can't be valued.

    Tables come through app_data.load_table: local files on a laptop, the
    data-latest release when hosted.

    source: "xp_components" (v1, decomposed: the default since 2026-11-27, see
    DECISIONS.md) or "xp" (v0, last-5). Same shape.
    """
    xp = load_table(source, processed)
    latest = load_table("prices", processed)
    names = load_table("players", processed)

    # Prices must be from the snapshot xp was made from, so both describe the same moment.
    as_of = xp["as_of"].iloc[0]
    if latest["snapshot_time"].max() != as_of:
        raise ValueError(f"xp is as of {as_of} but prices are as of "
                         f"{latest['snapshot_time'].max()}: run python src/build_all.py")
    prices = latest.set_index("player_code")["now_cost"].rename("price")

    xp_wide = xp.pivot(index="player_code", columns="gw", values="xp")
    info = xp.drop_duplicates("player_code").set_index("player_code")[["team_code", "position"]]
    season_names = names[names["season"] == xp["season"].iloc[0]].set_index("player_code")["web_name"]

    players = info.join(prices, how="inner").join(season_names)
    players["price"] = players["price"].astype(int)
    return players, xp_wide.loc[players.index]


def check_plan(plan: Plan, players: pd.DataFrame, gws: list[int],
               budget: int = BUDGET) -> list[str]:
    """Every FPL rule the plan breaks, in words. An empty list = legal.

    Written as a plain checker, separate from the solver, so the tests don't
    trust the MILP to police itself: if a constraint is missing from the model,
    this catches it.
    """
    problems = []
    squad = list(plan.squad)
    if len(squad) != 15 or len(set(squad)) != 15:
        problems.append(f"squad must be 15 different players, got {len(set(squad))} of {len(squad)}")
    unknown = set(squad) - set(players.index)
    if unknown:
        return problems + [f"unknown players {sorted(unknown)}"]

    sq = players.loc[squad]
    for pos, n in SQUAD.items():
        if (sq["position"] == pos).sum() != n:
            problems.append(f"need {n} {pos}, got {(sq['position'] == pos).sum()}")
    clubs = sq["team_code"].value_counts()
    for club, n in clubs[clubs > MAX_PER_CLUB].items():
        problems.append(f"{n} players from club {club} (max {MAX_PER_CLUB})")
    cost = int(sq["price"].sum())
    if cost > budget:
        problems.append(f"cost {cost} over budget {budget}")

    for gw in gws:
        xi = list(plan.starters.get(gw, []))
        if len(xi) != XI_SIZE or len(set(xi)) != XI_SIZE:
            problems.append(f"GW{gw}: need {XI_SIZE} different starters, got {len(set(xi))}")
        if not set(xi) <= set(squad):
            problems.append(f"GW{gw}: starters not in the squad {sorted(set(xi) - set(squad))}")
            continue
        pos_counts = players.loc[xi, "position"].value_counts()
        for pos, (lo, hi) in XI_LIMITS.items():
            if not lo <= pos_counts.get(pos, 0) <= hi:
                problems.append(f"GW{gw}: {pos_counts.get(pos, 0)} {pos} starting (allowed {lo}-{hi})")
        if plan.captain.get(gw) not in xi:
            problems.append(f"GW{gw}: captain {plan.captain.get(gw)} is not a starter")
    return problems


def score_plan(plan: Plan, xp_wide: pd.DataFrame, delta: float = DELTA,
               bench_weight: float = BENCH_WEIGHT) -> float:
    """The objective at the top of this file, computed by hand for a given plan.
    Lets the tests compare the solver's answer with squads built by hand."""
    total = 0.0
    for t, gw in enumerate(xp_wide.columns):
        xi = set(plan.starters[gw])
        week = 0.0
        for p in plan.squad:
            pts = xp_wide.at[p, gw]
            week += pts if p in xi else bench_weight * pts
        week += xp_wide.at[plan.captain[gw], gw]          # captain counts twice
        total += delta ** t * week
    return total


def add_lineups(prob: pulp.LpProblem, in_squad: dict, players: pd.DataFrame,
                xp_wide: pd.DataFrame, delta: float, bench_weight: float):
    """The part the wildcard and the transfer planner share: each gameweek's XI
    and captain, chosen from whoever is in the squad that week.

    in_squad[p, gw] is 1 if player p is in the squad in gameweek gw: the same
    variable x[p] every week for a wildcard, a different x[p, gw] per week in
    the planner. Adds s[p, gw] (starts) and c[p, gw] (captain) with their rules,
    and returns them with the points expression

        sum over t of delta^(t-1) * sum over p of xp * (s + c + bench_weight * (in_squad - s))
    """
    gws = list(xp_wide.columns)
    keys = list(in_squad)
    s = {k: prob.add_variable(f"s_{k[0]}_{k[1]}", cat="Binary") for k in keys}
    c = {k: prob.add_variable(f"c_{k[0]}_{k[1]}", cat="Binary") for k in keys}
    pos = players["position"]
    for gw in gws:
        week = [k for k in keys if k[1] == gw]
        prob += pulp.lpSum(s[k] for k in week) == XI_SIZE, f"xi_{gw}"
        for position, (lo, hi) in XI_LIMITS.items():
            starters = pulp.lpSum(s[k] for k in week if pos[k[0]] == position)
            prob += starters >= lo, f"xi_min_{position}_{gw}"
            prob += starters <= hi, f"xi_max_{position}_{gw}"
        prob += pulp.lpSum(c[k] for k in week) == 1, f"one_captain_{gw}"
    for k in keys:
        prob += s[k] <= in_squad[k], f"starts_only_if_owned_{k[0]}_{k[1]}"
        prob += c[k] <= s[k], f"captain_starts_{k[0]}_{k[1]}"
    weight = {gw: delta ** t for t, gw in enumerate(gws)}
    points = pulp.lpSum(weight[k[1]] * xp_wide.at[k] * (s[k] + c[k] + bench_weight * (in_squad[k] - s[k]))
                        for k in keys)
    return s, c, points


def solve(prob: pulp.LpProblem) -> None:
    prob.solve(pulp.HiGHS(msg=False))
    status = pulp.LpStatus[prob.status]
    if status != "Optimal":
        raise RuntimeError(f"{prob.name}: solver status {status}")


def read_lineups(s: dict, c: dict, gws: list[int]) -> tuple[dict, dict]:
    """Binary values come back as 0.9999999, hence > 0.5, never == 1."""
    starters = {gw: sorted(k[0] for k in s if k[1] == gw and s[k].value() > 0.5) for gw in gws}
    captain = {gw: next(k[0] for k in c if k[1] == gw and c[k].value() > 0.5) for gw in gws}
    return starters, captain


def solve_wildcard(players: pd.DataFrame, xp_wide: pd.DataFrame, budget: int = BUDGET,
                   delta: float = DELTA, bench_weight: float = BENCH_WEIGHT) -> Plan:
    """The MILP at the top of this file. One squad x[p] for all gameweeks; the XI
    and captain may change every week (add_lineups).

    Why not sort by xp per £m and take the top ones? The constraints interact:
    a cheap bench lets you afford premiums in the XI, bench players count only
    a tenth, the captain's points count double (so one premium is worth more
    than two mid-priced players with the same total), and the club limit and
    quotas can make the "best value" player unusable. greedy_wildcard below is
    that heuristic, for comparison.
    """
    gws = list(xp_wide.columns)
    prob = pulp.LpProblem("wildcard", pulp.LpMaximize)
    x = {p: prob.add_variable(f"x_{p}", cat="Binary") for p in players.index}
    s, c, points = add_lineups(prob, {(p, gw): x[p] for p in players.index for gw in gws},
                               players, xp_wide, delta, bench_weight)
    prob += points
    add_squad_rules(prob, x, players, budget, name="")
    solve(prob)
    starters, captain = read_lineups(s, c, gws)
    return Plan(squad=sorted(p for p in x if x[p].value() > 0.5), starters=starters, captain=captain)


def add_squad_rules(prob: pulp.LpProblem, x: dict, players: pd.DataFrame,
                    budget: int | None, name: str) -> None:
    """2/5/5/3, at most 3 per club and (if a budget is given) cost <= budget,
    for one squad x[p]."""
    for position, n in SQUAD.items():
        prob += pulp.lpSum(x[p] for p in x if players.at[p, "position"] == position) == n, \
            f"quota_{position}{name}"
    for club, members in players.groupby("team_code").groups.items():
        prob += pulp.lpSum(x[p] for p in members if p in x) <= MAX_PER_CLUB, f"club_{club}{name}"
    if budget is not None:
        prob += pulp.lpSum(players.at[p, "price"] * x[p] for p in x) <= budget, f"budget{name}"


def greedy_wildcard(players: pd.DataFrame, xp_wide: pd.DataFrame, budget: int = BUDGET) -> Plan:
    """The heuristic the MILP has to beat: walk players in order of total xp per
    £m and take each one that still fits the quotas, the club limit and the
    money left (keeping enough for the cheapest way to fill the open places).
    Then the best legal XI and captain each week, exactly as the MILP would."""
    total = xp_wide.sum(axis=1)
    order = (total / players["price"]).sort_values(ascending=False).index
    need = dict(SQUAD)
    clubs: dict[int, int] = {}
    squad, spent = [], 0
    cheapest = players.groupby("position")["price"].min()
    for p in order:
        pos, club, price = players.at[p, "position"], players.at[p, "team_code"], players.at[p, "price"]
        if need[pos] == 0 or clubs.get(club, 0) == MAX_PER_CLUB:
            continue
        reserve = sum(cheapest[q] * (n - (q == pos)) for q, n in need.items())
        if spent + price + reserve > budget:
            continue
        squad.append(p); spent += price; need[pos] -= 1; clubs[club] = clubs.get(club, 0) + 1
    return best_lineups(squad, players, xp_wide)


def best_lineups(squad: list[int], players: pd.DataFrame, xp_wide: pd.DataFrame) -> Plan:
    """Best XI and captain each week for a FIXED squad (a tiny MILP: with the
    squad fixed, the formation rules are the only thing left to decide)."""
    gws = list(xp_wide.columns)
    prob = pulp.LpProblem("lineups", pulp.LpMaximize)
    s, c, points = add_lineups(prob, {(p, gw): 1 for p in squad for gw in gws},
                               players, xp_wide, delta=1.0, bench_weight=0.0)
    prob += points
    solve(prob)
    starters, captain = read_lineups(s, c, gws)
    return Plan(squad=sorted(squad), starters=starters, captain=captain)


def print_plan(plan: Plan, players: pd.DataFrame, xp_wide: pd.DataFrame) -> None:
    sq = players.loc[plan.squad].copy()
    sq["xp_total"] = xp_wide.loc[plan.squad].sum(axis=1)
    first = xp_wide.columns[0]
    sq["role"] = ["C" if p == plan.captain[first] else ("XI" if p in plan.starters[first] else "bench")
                  for p in sq.index]
    order = {pos: k for k, pos in enumerate(SQUAD)}
    sq = sq.sort_values(["position", "xp_total"], key=lambda s: s.map(order) if s.name == "position" else -s)
    print(sq[["web_name", "position", "team_code", "price", "xp_total", "role"]].to_string())
    print(f"cost {sq['price'].sum() / 10:.1f}m   objective {score_plan(plan, xp_wide):.1f}"
          f"   (role = GW{first})")


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xp", default="xp_components", choices=["xp", "xp_components"])
    args = ap.parse_args()
    players, xp_wide = load_inputs(source=args.xp)
    plan = solve_wildcard(players, xp_wide)
    problems = check_plan(plan, players, list(xp_wide.columns))
    assert not problems, problems
    print_plan(plan, players, xp_wide)
    greedy = greedy_wildcard(players, xp_wide)
    assert not check_plan(greedy, players, list(xp_wide.columns))
    print(f"greedy (xp per £m) objective {score_plan(greedy, xp_wide):.1f}, "
          f"{len(set(greedy.squad) & set(plan.squad))} of 15 players in common")


if __name__ == "__main__":
    main()
