"""Transfer planner: the best transfers for a real squad over the next few gameweeks (MILP).

Run from the project root:
    python src/planner.py 123456                   # your FPL team ID
    python src/planner.py 123456 --no-hits --options 3 --horizon 4

Stage 3. The wildcard (src/wildcard.py) picks one squad for every gameweek.
This is the same problem with time added: the squad x[p,t] may change between
gameweeks, but every change is a transfer, and transfers cost.

    x[p,t] = x[p,t-1] + buy[p,t] - sell[p,t]          squad flow, x[p,t0-1] = what you own now
    bank_t = bank_{t-1} + sum sell * selling_price - sum buy * price   >= 0
    n_t    = sum over p of buy[p,t]                    transfers made before gameweek t
    n_t    = free_t + hits_t                           free ones first, each extra one costs 4
    free_t <= ft_t                                     ft = free transfers available
    ft_{t+1} <= ft_t - free_t + 1,  ft_{t+1} <= 5     unused ones carry over, at most 5 banked

    maximize  sum over t of delta^(t-1) * (lineup points_t - 4 * hits_t)

with the lineup points, XI and captain rules shared with the wildcard
(wildcard.add_lineups). The ft constraints are "<=" because more free
transfers never hurt, so the solver always pushes ft up to the rule's limit.

Rolling horizon: plan 4-6 gameweeks, make only this week's transfers, re-plan
next week with new xP. The later weeks are there so this week's decision
knows about next week (e.g. roll a transfer now to make two next week).

Assumptions (the honest list):
  - Prices stay fixed over the horizon. A player bought in the plan sells for
    what he cost; a player you own now sells for his selling price
    (purchase + half the rise, rounded down: src/fpl_sync.py).
  - No chips. Free transfers banked at the end of the horizon are worth 0 here,
    which only matters for the last planned weeks, never executed.
  - xp is the input, so the gain shown is the gain *in xP*. Picks that look best
    are on average the overrated ones (the optimizer's curse, INTERVIEW.md).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import pulp

from wildcard import (BENCH_WEIGHT, DELTA, Plan, add_lineups, add_squad_rules, best_lineups,
                      check_plan, load_inputs, read_lineups, score_plan, solve)

HIT_COST = 4
MAX_FREE_TRANSFERS = 5
PROCESSED = Path("data/processed")


@dataclass
class TransferPlan:
    """One option. Every dict is keyed by gameweek (the columns of xp_wide)."""
    buys: dict[int, list[int]]        # player_codes bought before that deadline
    sells: dict[int, list[int]]
    hits: dict[int, int]              # number of -4s taken that week
    squads: dict[int, list[int]]      # 15 player_codes after that week's transfers
    starters: dict[int, list[int]]
    captain: dict[int, int]
    bank: dict[int, int]              # tenths of £m after that week's transfers
    free_transfers: dict[int, int]    # available before that week's transfers

    def week(self, gw: int) -> Plan:
        return Plan(squad=self.squads[gw], starters={gw: self.starters[gw]},
                    captain={gw: self.captain[gw]})


def plan_transfers(owned: dict[int, int], bank: int, free_transfers: int,
                   players: pd.DataFrame, xp_wide: pd.DataFrame, *,
                   delta: float = DELTA, bench_weight: float = BENCH_WEIGHT,
                   hit_cost: float = HIT_COST, max_hits: int | None = None,
                   lock: tuple = (), ban: tuple = (), n_options: int = 1,
                   wildcard_first: bool = False) -> list[TransferPlan]:
    """The best `n_options` plans whose THIS-week transfers all differ.

    owned: player_code -> selling price (tenths of £m) for your 15 players.
    players / xp_wide: as from wildcard.load_inputs (every owned player must be in them).
    max_hits: hits allowed per week (None = no limit, 0 = free transfers only).
    lock: players who must stay; ban: players who may not be bought.

    Options 2 and 3 come from re-solving with a "no-good cut" that forbids the
    exact set of this-week moves already returned (the usual trick for the
    k best solutions of a binary program).

    wildcard_first: the first week is a wildcard (unlimited free transfers, e.g.
    a new team picking 15 from £100m with owned={}), and the normal rules apply
    from the week after (1 free transfer, banking up to 5, -4 per extra). So the
    squad is chosen together with the transfers planned after it, instead of
    as one squad held for the whole horizon (what wildcard.solve_wildcard does).
    """
    gws = list(xp_wide.columns)
    missing = set(owned) - set(players.index)
    if missing:
        raise ValueError(f"owned players with no price or xp: {sorted(missing)}")
    prev = {gw: (gws[k - 1] if k else None) for k, gw in enumerate(gws)}
    pool = list(players.index)
    price = players["price"]

    prob = pulp.LpProblem("transfers", pulp.LpMaximize)
    x = {(p, gw): prob.add_variable(f"x_{p}_{gw}", cat="Binary") for p in pool for gw in gws}
    buy = {k: prob.add_variable(f"buy_{k[0]}_{k[1]}", cat="Binary") for k in x}
    sell = {k: prob.add_variable(f"sell_{k[0]}_{k[1]}", cat="Binary") for k in x}
    money = {gw: prob.add_variable(f"bank_{gw}", lowBound=0) for gw in gws}
    free = {gw: prob.add_variable(f"free_{gw}", lowBound=0, cat="Integer") for gw in gws}
    hits = {gw: prob.add_variable(f"hits_{gw}", lowBound=0, upBound=max_hits, cat="Integer") for gw in gws}
    ft = {gw: prob.add_variable(f"ft_{gw}", lowBound=0, upBound=MAX_FREE_TRANSFERS, cat="Integer")
          for gw in gws}

    def before(p, gw):
        return x[p, prev[gw]] if prev[gw] is not None else int(p in owned)

    sell_price = {p: owned.get(p, price[p]) for p in pool}
    for gw in gws:
        for p in pool:
            prob += x[p, gw] == before(p, gw) + buy[p, gw] - sell[p, gw], f"flow_{p}_{gw}"
            prob += buy[p, gw] + sell[p, gw] <= 1, f"buy_or_sell_{p}_{gw}"
        last_bank = money[prev[gw]] if prev[gw] is not None else bank
        prob += money[gw] == last_bank + pulp.lpSum(sell_price[p] * sell[p, gw] - price[p] * buy[p, gw]
                                                    for p in pool), f"bank_{gw}"
        if wildcard_first and prev[gw] is None:     # unlimited and free; uses up no free transfer
            prob += hits[gw] == 0, "wildcard_no_hits"
            prob += free[gw] == 0, "wildcard_free"
            prob += ft[gw] == 0, "ft_start"          # so the week after starts with exactly 1
        else:
            prob += pulp.lpSum(buy[p, gw] for p in pool) == free[gw] + hits[gw], f"transfers_{gw}"
            prob += free[gw] <= ft[gw], f"free_limit_{gw}"
        if prev[gw] is None:
            if not wildcard_first:
                prob += ft[gw] == min(free_transfers, MAX_FREE_TRANSFERS), "ft_start"
        else:
            prob += ft[gw] <= ft[prev[gw]] - free[prev[gw]] + 1, f"ft_carry_{gw}"
        add_squad_rules(prob, {p: x[p, gw] for p in pool}, players, budget=None, name=f"_{gw}")
        for p in lock:
            prob += x[p, gw] == 1, f"lock_{p}_{gw}"
        for p in ban:
            if p not in owned:
                prob += buy[p, gw] == 0, f"ban_{p}_{gw}"

    s, c, points = add_lineups(prob, x, players, xp_wide, delta, bench_weight)
    weight = {gw: delta ** t for t, gw in enumerate(gws)}
    prob += points - hit_cost * pulp.lpSum(weight[gw] * hits[gw] for gw in gws)

    first = gws[0]
    moves = [buy[p, first] for p in pool] + [sell[p, first] for p in pool]
    options = []
    for k in range(n_options):
        try:
            solve(prob)
        except RuntimeError:
            break                                   # fewer distinct options exist than asked for
        starters, captain = read_lineups(s, c, gws)
        buys = {gw: sorted(p for p in pool if buy[p, gw].value() > 0.5) for gw in gws}
        n_hits = {gw: round(hits[gw].value()) for gw in gws}
        options.append(TransferPlan(
            buys=buys,
            sells={gw: sorted(p for p in pool if sell[p, gw].value() > 0.5) for gw in gws},
            hits=n_hits,
            squads={gw: sorted(p for p in pool if x[p, gw].value() > 0.5) for gw in gws},
            starters=starters, captain=captain,
            bank={gw: round(money[gw].value()) for gw in gws},
            free_transfers=replay_free_transfers(free_transfers, buys, n_hits, gws, wildcard_first)))
        chosen = [v for v in moves if v.value() > 0.5]
        prob += (pulp.lpSum(chosen) - pulp.lpSum(v for v in moves if v.value() <= 0.5)
                 <= len(chosen) - 1), f"not_option_{k}"
    return options


def candidate_pool(players: pd.DataFrame, xp_wide: pd.DataFrame, owned, top: int = 25,
                   cheapest: int = 5) -> pd.DataFrame:
    """Shrink ~670 buyable players to ~120 before solving: your squad, the `top`
    per position by total xp, and the `cheapest` per position (bench filler that
    frees money for the XI). Not provably exact, so it was checked: on team
    2370517 (2026-11-27) the optimum was the same with the full pool and with
    top = 15, 25 and 40, and each solve took about a third of the time."""
    total = xp_wide.sum(axis=1)
    keep = set(owned)
    for _, group in players.groupby("position"):
        keep |= set(total[group.index].nlargest(top).index)
        keep |= set(group["price"].nsmallest(cheapest).index)
    return players.loc[sorted(keep)]


def replay_free_transfers(start: int, buys: dict, hits: dict, gws: list[int],
                          wildcard_first: bool = False) -> dict[int, int]:
    """Free transfers available before each week. Not read from the solver's ft:
    those are "<=" bounds, and where a free transfer is worth nothing (the last
    week) the solver may leave ft below what the rules give.
    A wildcard first week reports 0 (its transfers are unlimited) and leaves 1."""
    ft, out = min(start, MAX_FREE_TRANSFERS), {}
    for k, gw in enumerate(gws):
        if wildcard_first and k == 0:
            out[gw], ft = 0, 1
            continue
        out[gw] = ft
        ft = min(MAX_FREE_TRANSFERS, ft - (len(buys[gw]) - hits[gw]) + 1)
    return out


def check_transfer_plan(plan: TransferPlan, owned: dict[int, int], bank: int, free_transfers: int,
                        players: pd.DataFrame, gws: list[int], max_hits: int | None = None,
                        wildcard_first: bool = False) -> list[str]:
    """Every rule the plan breaks, in words; empty = legal. Replays the plan
    week by week in plain Python, independent of the MILP (like check_plan)."""
    problems = []
    squad, money, ft = set(owned), bank, min(free_transfers, MAX_FREE_TRANSFERS)
    sell_price = dict(owned)
    for k, gw in enumerate(gws):
        wildcard = wildcard_first and k == 0
        buys, sells = set(plan.buys[gw]), set(plan.sells[gw])
        if not sells <= squad:
            problems.append(f"GW{gw}: sells players not owned {sorted(sells - squad)}")
        if buys & squad:
            problems.append(f"GW{gw}: buys players already owned {sorted(buys & squad)}")
        squad = (squad - sells) | buys
        if squad != set(plan.squads[gw]):
            problems.append(f"GW{gw}: squad doesn't follow from the transfers")
        money += sum(sell_price.get(p, players.at[p, "price"]) for p in sells)
        money -= sum(players.at[p, "price"] for p in buys)
        for p in buys:
            sell_price[p] = players.at[p, "price"]  # prices fixed: sells for what he cost
        if money < 0:
            problems.append(f"GW{gw}: bank {money} below zero")
        if money != plan.bank[gw]:
            problems.append(f"GW{gw}: bank {plan.bank[gw]} reported, {money} replayed")
        need_hits = 0 if wildcard else max(0, len(buys) - ft)
        if plan.hits[gw] != need_hits:
            problems.append(f"GW{gw}: {plan.hits[gw]} hits for {len(buys)} transfers with {ft} free")
        if max_hits is not None and need_hits > max_hits:
            problems.append(f"GW{gw}: {need_hits} hits, at most {max_hits} allowed")
        if plan.free_transfers[gw] != (0 if wildcard else ft):
            problems.append(f"GW{gw}: {plan.free_transfers[gw]} free transfers reported, {ft} replayed")
        ft = 1 if wildcard else min(MAX_FREE_TRANSFERS, ft - (len(buys) - need_hits) + 1)
        problems += [f"GW{gw}: {msg}" for msg in check_plan(plan.week(gw), players, [gw], budget=10**9)]
    return problems


def score_transfer_plan(plan: TransferPlan, xp_wide: pd.DataFrame, delta: float = DELTA,
                        bench_weight: float = BENCH_WEIGHT, hit_cost: float = HIT_COST) -> float:
    """The planner's objective, computed by hand for a given plan."""
    return sum(delta ** t * (score_plan(plan.week(gw), xp_wide[[gw]], 1.0, bench_weight)
                             - hit_cost * plan.hits[gw])
               for t, gw in enumerate(xp_wide.columns))


def no_transfers(owned: dict[int, int], bank: int, free_transfers: int,
                 players: pd.DataFrame, xp_wide: pd.DataFrame) -> TransferPlan:
    """The plan every option is compared with: keep the squad, pick the best
    XI and captain each week."""
    gws = list(xp_wide.columns)
    lineups = best_lineups(sorted(owned), players, xp_wide)
    none, zero = {gw: [] for gw in gws}, {gw: 0 for gw in gws}
    return TransferPlan(buys=none, sells=none, hits=zero, squads={gw: sorted(owned) for gw in gws},
                        starters=lineups.starters, captain=lineups.captain,
                        bank={gw: bank for gw in gws},
                        free_transfers=replay_free_transfers(free_transfers, none, zero, gws))


def pair_moves(plan: TransferPlan, gw: int, players: pd.DataFrame) -> list[tuple[int, int]]:
    """(out, in) pairs for display. Every week keeps 2/5/5/3, so each position
    sells exactly as many as it buys; pair them in order of price."""
    pos = players["position"]
    pairs = []
    for position in ("GK", "DEF", "MID", "FWD"):
        outs = sorted((p for p in plan.sells[gw] if pos[p] == position), key=players["price"].get)
        ins = sorted((p for p in plan.buys[gw] if pos[p] == position), key=players["price"].get)
        pairs += zip(outs, ins)
    return pairs


@dataclass
class TeamPlans:
    """What plan_for_team returns: everything the CLI and the website show."""
    players: pd.DataFrame           # the candidate pool the options were chosen from
    xp_wide: pd.DataFrame           # its xp, the planned gameweeks only
    options: list[TransferPlan]
    gains: list[float]              # each option's objective minus base
    base: float                     # objective of making no transfers
    current: TransferPlan           # that no-transfers plan (your squad's best XI each week)


def plan_for_team(team, players: pd.DataFrame, xp_wide: pd.DataFrame, *, horizon: int = 6,
                  n_options: int = 3, max_hits: int | None = None,
                  lock: tuple = (), ban: tuple = ()) -> TeamPlans:
    """Plan for a synced team (fpl_sync.TeamState): pool, solve, score, and
    re-check every option with the independent checker before returning it."""
    xp_wide = xp_wide.iloc[:, :horizon]
    if xp_wide.columns[0] != team.next_gw:
        raise ValueError(f"xp starts at GW{xp_wide.columns[0]} but the team plans for "
                         f"GW{team.next_gw}: the data is out of date")
    owned = {p.player_code: p.selling_price for p in team.squad}
    missing = set(owned) - set(players.index)
    if missing:
        names = [p.web_name for p in team.squad if p.player_code in missing]
        raise ValueError(f"no price or xP for {names} (left the league?): sell them in the FPL app first")
    players = candidate_pool(players, xp_wide, owned)
    xp_wide = xp_wide.loc[players.index]
    args = (owned, team.bank, team.free_transfers_left, players, xp_wide)
    options = plan_transfers(*args, max_hits=max_hits, n_options=n_options, lock=lock, ban=ban)
    for opt in options:
        problems = check_transfer_plan(opt, *args[:3], players, list(xp_wide.columns), max_hits)
        assert not problems, problems
    current = no_transfers(*args)
    base = score_transfer_plan(current, xp_wide)
    return TeamPlans(players, xp_wide, options,
                     [score_transfer_plan(o, xp_wide) - base for o in options], base, current)


def codes_named(names: list[str], players: pd.DataFrame) -> tuple:
    """Player codes for names typed on the command line (web_name, any case).
    A name that matches several players (two Silvas) selects all of them."""
    lower = players["web_name"].str.lower()
    codes = []
    for n in names:
        hits = list(players.index[lower == n.lower()])
        if not hits:
            raise SystemExit(f"no player called {n!r} (use the FPL web name, e.g. Haaland)")
        codes += hits
    return tuple(codes)


def main() -> None:
    import argparse

    from fpl_sync import FplApiError, sync_team
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("entry_id", type=int, help="FPL team ID")
    ap.add_argument("--horizon", type=int, default=6, help="gameweeks to plan (default 6)")
    ap.add_argument("--options", type=int, default=3, help="how many alternatives (default 3)")
    ap.add_argument("--no-hits", action="store_true", help="free transfers only")
    ap.add_argument("--lock", nargs="*", default=[], metavar="NAME", help="players of yours to keep")
    ap.add_argument("--ban", nargs="*", default=[], metavar="NAME", help="players not to buy")
    ap.add_argument("--xp", default="xp_components", choices=["xp", "xp_components"])
    args = ap.parse_args()

    try:
        team = sync_team(args.entry_id, PROCESSED)
    except FplApiError as exc:
        raise SystemExit(f"Error: {exc}")
    players, xp_wide = load_inputs(PROCESSED, source=args.xp)
    try:
        lock = codes_named(args.lock, players.loc[[p.player_code for p in team.squad]])
        ban = codes_named(args.ban, players)
        result = plan_for_team(team, players, xp_wide, horizon=args.horizon, n_options=args.options,
                               max_hits=0 if args.no_hits else None, lock=lock, ban=ban)
    except ValueError as exc:
        raise SystemExit(f"Error: {exc}")
    players, xp_wide, options, base = result.players, result.xp_wide, result.options, result.base
    gws = list(xp_wide.columns)

    name = players["web_name"].to_dict()
    print(f"{team.team_name}: bank £{team.bank / 10:.1f}m, {team.free_transfers_left} free transfers, "
          f"GW{gws[0]}-{gws[-1]}, xp = {args.xp}")
    print(f"no transfers: objective {base:.1f}"
          + (f" | locked {[name[p] for p in lock]}" if lock else "")
          + (f" | banned {[name[p] for p in ban]}" if ban else ""))
    for k, opt in enumerate(options, 1):
        print(f"\nOption {k}: {result.gains[k - 1]:+.1f} vs no transfers")
        for gw in gws:
            if opt.buys[gw]:
                pairs = ", ".join(f"{name[o]} -> {name[i]}" for o, i in pair_moves(opt, gw, players))
                hit = f" (-{HIT_COST * opt.hits[gw]})" if opt.hits[gw] else ""
                when = "THIS WEEK" if gw == gws[0] else "planned"
                print(f"  GW{gw} {when}: {pairs}{hit}   bank after £{opt.bank[gw] / 10:.1f}m")
        if not opt.buys[gws[0]]:
            print(f"  GW{gws[0]} THIS WEEK: no transfer (roll it)")
        print(f"  GW{gws[0]} captain {name[opt.captain[gws[0]]]}, bench "
              f"{', '.join(name[p] for p in opt.squads[gws[0]] if p not in opt.starters[gws[0]])}")
    print("\nOnly this week's moves are meant to be made; re-run next week.")


if __name__ == "__main__":
    main()
