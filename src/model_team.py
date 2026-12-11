"""The model's own FPL team, run in public: picked before every deadline, scored after.

    python src/model_team.py            decide if a deadline is due, then rebuild the tables
    python src/model_team.py --force    decide the next gameweek now (the first squad, or by hand)

Why: a walk-forward Spearman is a statistic; a team with a score is a result
anyone can check. Every decision is written to data/model_team/gwNN.json and
committed by the daily job, so git's timestamps prove the picks came BEFORE
the matches. A decision is never changed after its deadline. Before the
deadline it can only be re-made by re-running the same algorithm
(`--redecide "reason"`, never a hand edit); the file then records when the
first version was made and why it was re-made, and git keeps both versions.

The rules it plays by:
- Every week, src/planner.py plans 6 weeks of transfers using each week's own
  xP (so fixture swings are timed, not averaged away) and only this week's
  moves are made; next week it plans again with new predictions.
- GW15 (its first week) is a wildcard from £100m, planned together with the
  transfers after it (planner.plan_transfers(wildcard_first=True)), not one
  squad held for six weeks.
- After that it plans from its real state (selling prices, bank, banked free
  transfers).
  Hits are allowed when the planner thinks they pay.
- A decision is made in the first daily run within DECIDE_WITHIN_H hours of
  the deadline: late enough for most team news, early enough for a person to
  copy the moves into the real FPL team (the mirror; see data/model_team/README.md).
- Scoring follows FPL: a starter with 0 minutes is replaced by the first bench
  player who played, if the formation stays legal (1 GK, 3+ DEF, 1+ FWD); the
  captain's points double, or the vice-captain's if the captain didn't play;
  each hit costs 4.

Tables (rebuilt by build_all, published for the website):
  model_team_picks  one row per gameweek per player: role, bench order, price paid, xp, points
  model_team_gw     one row per gameweek: moves, hits, bank, expected vs actual, FPL average
"""
import argparse
import gzip
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from fpl_sync import selling_price
from planner import HIT_COST, MAX_FREE_TRANSFERS, candidate_pool, check_transfer_plan, plan_transfers
from deadline_gate import in_final_window
from wildcard import load_inputs

PROCESSED = Path("data/processed")
MODEL_DIR = Path("data/model_team")
RAW_DAILY = Path("data/raw/daily")
FIRST_GW = 15
BUDGET = 1000                 # tenths of £m: every new FPL team starts with £100.0m
DECIDE_WITHIN_H = 48
MIN_DEF, MIN_FWD = 3, 1


# --------------------------------------------------------------------------- reading state

def load_decisions(model_dir: Path = MODEL_DIR) -> dict[int, dict]:
    return {int(p.stem[2:]): json.loads(p.read_text()) for p in sorted(model_dir.glob("gw*.json"))}


def current_state(decisions: dict[int, dict]) -> dict:
    """After the last decision: squad with purchase prices, bank, free transfers for next week."""
    last = decisions[max(decisions)]
    used_free = len(last["buys"]) - last["hits"] if not last["wildcard"] else 0
    ft = 1 if last["wildcard"] else min(last["free_transfers"] - used_free + 1, MAX_FREE_TRANSFERS)
    return {"squad": {int(k): v for k, v in last["purchase_price"].items()}, "bank": last["bank"],
            "free_transfers": max(ft, 1)}


def latest_events(raw_daily: Path = RAW_DAILY) -> pd.DataFrame:
    """FPL's gameweek list from the newest snapshot: deadline, finished, average and highest score."""
    newest = sorted(raw_daily.iterdir())[-1]
    with gzip.open(newest / "bootstrap-static.json.gz", "rt") as f:
        events = json.load(f)["events"]
    out = pd.DataFrame(events)[["id", "deadline_time", "finished", "average_entry_score", "highest_score"]]
    out["deadline_time"] = pd.to_datetime(out["deadline_time"], utc=True)
    return out.rename(columns={"id": "gw"})


def due(now: datetime, deadline: datetime, within_h: float = DECIDE_WITHIN_H) -> bool:
    return now < deadline <= now + timedelta(hours=within_h)


# --------------------------------------------------------------------------- deciding

def lineup(starters: list[int], squad: list[int], captain: int, players: pd.DataFrame, xp: pd.Series) -> dict:
    """Bench order (GK first, then outfield by xp) and vice-captain (best other starter)."""
    bench = sorted((p for p in squad if p not in starters),
                   key=lambda p: (players.at[p, "position"] != "GK", -xp.get(p, 0.0)))
    vice = max((p for p in starters if p != captain), key=lambda p: xp.get(p, 0.0))
    return {"starters": sorted(starters, key=lambda p: ["GK", "DEF", "MID", "FWD"].index(players.at[p, "position"])),
            "bench": bench, "captain": captain, "vice_captain": vice}


def decide_gw(gw: int, decisions: dict[int, dict], players: pd.DataFrame, xp_wide: pd.DataFrame,
              now: datetime, deadline: datetime, as_of: str = "") -> dict:
    """One gameweek's decision, checked by the independent rule checkers before it is returned."""
    xp_wide = xp_wide.loc[:, [g for g in xp_wide.columns if g >= gw]]
    if xp_wide.columns[0] != gw:
        raise ValueError(f"xp starts at GW{xp_wide.columns[0]}, not GW{gw}: rebuild the data first")
    price = players["price"]
    gws = list(xp_wide.columns)
    if not decisions:
        # The first week: a wildcard from £100m, planned together with the transfers
        # after it (1 free a week from GW+1). So a player whose good fixtures start
        # next week can be planned in for next week instead of bought now.
        pool = candidate_pool(players, xp_wide, {})
        plan = plan_transfers({}, BUDGET, 0, pool, xp_wide.loc[pool.index], wildcard_first=True)[0]
        problems = check_transfer_plan(plan, {}, BUDGET, 0, pool, gws, wildcard_first=True)
        squad, starters, captain = plan.squads[gw], plan.starters[gw], plan.captain[gw]
        buys, sells, hits, ft = list(squad), [], 0, 0
        bank = plan.bank[gw]
        paid = {p: int(price[p]) for p in squad}
        wildcard = True
    else:
        state = current_state(decisions)
        owned = {p: selling_price(paid, int(price[p])) for p, paid in state["squad"].items()}
        pool = candidate_pool(players, xp_wide, owned)
        plan = plan_transfers(owned, state["bank"], state["free_transfers"], pool, xp_wide.loc[pool.index])[0]
        problems = check_transfer_plan(plan, owned, state["bank"], state["free_transfers"], pool, gws)
        squad, starters, captain = plan.squads[gw], plan.starters[gw], plan.captain[gw]
        buys, sells, hits, ft = plan.buys[gw], plan.sells[gw], plan.hits[gw], state["free_transfers"]
        bank = plan.bank[gw]
        paid = {p: (int(price[p]) if p in buys else state["squad"][p]) for p in squad}
        wildcard = False
    if problems:
        raise RuntimeError(f"GW{gw} decision breaks the rules: {problems}")
    xp_now = xp_wide[gw]
    horizon = xp_wide.sum(axis=1)
    return {"gw": gw, "decided_at": now.isoformat(timespec="seconds"),
            "deadline": deadline.isoformat(timespec="seconds"), "wildcard": wildcard,
            "squad": sorted(int(p) for p in squad), **lineup(list(starters), list(squad), captain, players, xp_now),
            "buys": sorted(int(p) for p in buys), "sells": sorted(int(p) for p in sells), "hits": int(hits),
            "free_transfers": int(ft), "bank": int(bank),
            "purchase_price": {str(int(p)): int(v) for p, v in paid.items()},
            "xp": {str(int(p)): round(float(xp_now.get(p, 0.0)), 3) for p in squad},
            # The reasons, saved with the decision so the website can replay them later:
            # each player's xP over the planning horizon (squad and the players sold),
            # and the three best captain options this week.
            "xp_horizon": {str(int(p)): round(float(horizon.get(p, 0.0)), 2) for p in list(squad) + list(sells)},
            "horizon_gws": [int(g) for g in xp_wide.columns],
            "captain_options": [[int(p), round(float(xp_now.get(p, 0.0)), 2)]
                                for p in sorted(starters, key=lambda p: -xp_now.get(p, 0.0))[:3]],
            # The moves it plans for the weeks after this one. Only this week's are made:
            # next week it plans again with new predictions, so these can change.
            "plan_ahead": [{"gw": int(g), "buys": sorted(int(p) for p in plan.buys[g]),
                            "sells": sorted(int(p) for p in plan.sells[g]), "hits": int(plan.hits[g]),
                            "gain": round(float(sum(xp_wide.loc[plan.buys[g]].sum(axis=0).loc[g:])
                                                - sum(xp_wide.loc[plan.sells[g]].sum(axis=0).loc[g:])), 2)}
                           for g in gws[1:]],
            "xp_as_of": as_of}


def decide(now: datetime | None = None, force: bool = False, processed: Path = PROCESSED,
           model_dir: Path = MODEL_DIR, raw_daily: Path = RAW_DAILY, redecide: str = "") -> Path | None:
    """Write the next gameweek's decision if its deadline is due (or force).

    Two stages. The first run within 48 h of the deadline writes an "early"
    decision (the fallback). A run in the final window, a few hours before the
    deadline (src/deadline_gate.py), re-makes it once as "final", with the
    latest team news. Otherwise never overwrites, except with redecide="<reason>"
    (by hand, next gameweek only, before its deadline). Past gameweeks are never touched."""
    now = now or datetime.now(timezone.utc)
    events = latest_events(raw_daily)
    upcoming = events[events["deadline_time"] > now].sort_values("gw")
    if upcoming.empty:
        return None
    nxt = upcoming.iloc[0]
    gw, deadline = int(nxt["gw"]), nxt["deadline_time"].to_pydatetime()
    path = model_dir / f"gw{gw:02d}.json"
    decisions = load_decisions(model_dir)
    previous = json.loads(path.read_text()) if path.exists() else None
    final_now = in_final_window(now, deadline)
    if gw < FIRST_GW:
        return None
    if previous:
        if redecide:
            reason = redecide
        elif final_now and previous.get("stage", "final") == "early":
            hours = (deadline - now).total_seconds() / 3600
            reason = (f"The final decision, {hours:.0f} hours before the deadline, with the latest team news. "
                      "The first one was a fallback in case this run failed.")
        else:
            return None
    elif not (force or due(now, deadline)):
        return None
    players, xp_wide = load_inputs(processed)
    as_of = str(pd.read_parquet(processed / "xp_components.parquet", columns=["as_of"])["as_of"].iloc[0])
    decision = decide_gw(gw, {g: d for g, d in decisions.items() if g < gw}, players, xp_wide, now, deadline,
                         as_of=as_of)
    if previous:
        decision["revised"] = {"first_decided_at": previous.get("revised", {}).get("first_decided_at",
                                                                               previous["decided_at"]),
                               "reason": reason}
    decision["stage"] = "final" if final_now else previous.get("stage", "final") if previous else "early"
    model_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(decision, indent=1) + "\n")
    return path


# --------------------------------------------------------------------------- scoring

def auto_subs(starters: list[int], bench: list[int], minutes: dict, position: dict) -> list[int]:
    """FPL's automatic substitutions: each starter with 0 minutes is replaced by the
    first bench player (in order) who played, keeping 1 GK, 3+ DEF and 1+ FWD.
    A goalkeeper can only be replaced by the bench goalkeeper."""
    xi, used = list(starters), set()
    for k, s in enumerate(list(xi)):
        if minutes.get(s, 0) > 0:
            continue
        for b in bench:
            if b in used or minutes.get(b, 0) <= 0:
                continue
            if (position[s] == "GK") != (position[b] == "GK"):
                continue
            trial = xi[:k] + [b] + xi[k + 1:]
            if not formation_ok(trial, position):
                continue
            xi[k], used = b, used | {b}
            break
    return xi


def formation_ok(xi: list[int], position: dict) -> bool:
    counts = pd.Series([position[p] for p in xi]).value_counts()
    return counts.get("GK", 0) == 1 and counts.get("DEF", 0) >= MIN_DEF and counts.get("FWD", 0) >= MIN_FWD


def score_gw(decision: dict, points: dict, minutes: dict, position: dict) -> dict:
    """Actual FPL points for one decided gameweek (after auto-subs, captaincy and hits)."""
    xi = auto_subs(decision["starters"], decision["bench"], minutes, position)
    captain = decision["captain"] if minutes.get(decision["captain"], 0) > 0 else decision["vice_captain"]
    armband = points.get(captain, 0) if captain in xi and minutes.get(captain, 0) > 0 else 0
    total = sum(points.get(p, 0) for p in xi) + armband
    return {"xi_final": xi, "captain_played": captain, "points_before_hits": total,
            "points": total - HIT_COST * decision["hits"]}


def build_tables(processed: Path = PROCESSED, model_dir: Path = MODEL_DIR,
                 raw_daily: Path = RAW_DAILY) -> tuple[pd.DataFrame, pd.DataFrame]:
    decisions = load_decisions(model_dir)
    if not decisions:
        return pd.DataFrame(), pd.DataFrame()
    pg = pd.read_parquet(processed / "player_gw.parquet")
    season = pd.read_parquet(processed / "xp_components.parquet")["season"].iloc[0]
    pg = pg[pg["season"] == season]
    events = latest_events(raw_daily).set_index("gw")
    picks, weeks, cumulative = [], [], 0
    for gw, d in sorted(decisions.items()):
        week = pg[pg["gw"] == gw].set_index("player_code")
        finished = bool(events.at[gw, "finished"]) if gw in events.index else False
        position = {p: week.at[p, "position"] if p in week.index else None for p in d["squad"]}
        missing_pos = [p for p, v in position.items() if v is None]
        if missing_pos:          # not in player_gw yet (no match played): take it from xp_components
            xc = pd.read_parquet(processed / "xp_components.parquet").drop_duplicates("player_code")
            position.update(xc.set_index("player_code")["position"].reindex(missing_pos).to_dict())
        pts = week["total_points"].to_dict()
        mins = week["minutes"].to_dict()
        result = score_gw(d, pts, mins, position) if finished else None
        exp = sum(d["xp"][str(p)] for p in d["starters"]) + d["xp"][str(d["captain"])]
        if result:
            cumulative += result["points"]
        weeks.append({"gw": gw, "decided_at": d["decided_at"], "deadline": d["deadline"], "wildcard": d["wildcard"],
                      "n_transfers": 0 if d["wildcard"] else len(d["buys"]), "hits": d["hits"],
                      "free_transfers": d["free_transfers"], "bank": d["bank"] / 10,
                      "expected": round(exp - HIT_COST * d["hits"], 2), "finished": finished,
                      "points": result["points"] if result else None,
                      "cumulative": cumulative if result else None,
                      "fpl_average": events.at[gw, "average_entry_score"] if finished else None,
                      "fpl_highest": events.at[gw, "highest_score"] if finished else None,
                      "captain": d["captain"], "vice_captain": d["vice_captain"],
                      "captain_played": result["captain_played"] if result else None,
                      "xp_as_of": d.get("xp_as_of", ""), "horizon_gws": len(d.get("horizon_gws", [])),
                      "captain_options": json.dumps(d.get("captain_options", [])),
                      "plan_ahead": json.dumps(d.get("plan_ahead", [])),
                      "revised": json.dumps(d.get("revised", {})),
                      "stage": d.get("stage", "final")})
        order = {p: k for k, p in enumerate(d["starters"] + d["bench"])}
        for p in d["squad"]:
            role = "XI" if p in d["starters"] else "bench"
            picks.append({"gw": gw, "player_code": p, "role": role, "slot": order[p],
                          "captain": p == d["captain"], "vice_captain": p == d["vice_captain"],
                          "bought": (not d["wildcard"]) and p in d["buys"],
                          "price_paid": d["purchase_price"][str(p)] / 10, "xp": d["xp"][str(p)],
                          "minutes": mins.get(p) if finished else None,
                          "points": pts.get(p, 0) if finished else None,
                          "counted": (p in result["xi_final"]) if result else None,
                          "xp_horizon": d.get("xp_horizon", {}).get(str(p))})
        for p in d["sells"]:
            picks.append({"gw": gw, "player_code": p, "role": "sold", "slot": 99, "captain": False,
                          "vice_captain": False, "bought": False, "price_paid": None, "xp": None,
                          "minutes": None, "points": None, "counted": None,
                          "xp_horizon": d.get("xp_horizon", {}).get(str(p))})
    picks, weeks = pd.DataFrame(picks), pd.DataFrame(weeks)
    picks.to_parquet(processed / "model_team_picks.parquet", index=False)
    weeks.to_parquet(processed / "model_team_gw.parquet", index=False)
    return picks, weeks


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--force", action="store_true", help="decide the next gameweek now, even if not due")
    ap.add_argument("--redecide", metavar="REASON", default="",
                    help="re-run the decision for the next gameweek (before its deadline only), saying why")
    args = ap.parse_args()
    path = decide(force=args.force, redecide=args.redecide)
    print(f"decided: {path}" if path else "no decision due")
    picks, weeks = build_tables()
    if len(weeks):
        done = weeks[weeks["finished"]]
        print(f"model_team: {len(weeks)} gameweeks decided, {len(done)} scored"
              + (f", {int(done['points'].sum())} points" if len(done) else ""))


if __name__ == "__main__":
    main()
