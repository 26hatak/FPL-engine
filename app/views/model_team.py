import json

import pandas as pd
import streamlit as st
from charts import season_bars
from common import ROOT, fixture_labels, footer, player_info, table
from pitch import pitch

REPO = "https://github.com/26hatak/FPL-engine"
ORDER = {"GK": 0, "DEF": 1, "MID": 2, "FWD": 3}

st.title("Watch it play")
st.markdown(
    "Every week the model runs its own FPL team with no human in the loop. Before each deadline it "
    "picks its transfers, lineup and captain, and the picks are locked in publicly, with a timestamp, "
    "before the matches. Pick a gameweek to see what it knew, what it did and why, and how it turned out.")

try:
    weeks, picks = table("model_team_gw"), table("model_team_picks")
except Exception:
    weeks = picks = pd.DataFrame()
if weeks.empty:
    st.info("The model hasn't picked its first squad yet. It does in the first daily run within 48 "
            "hours of the next deadline.")
    footer()
    st.stop()

info = player_info()
weeks = weeks.sort_values("gw").reset_index(drop=True)
done = weeks[weeks["finished"]]
config_path = ROOT / "data" / "model_team" / "config.json"
entry_id = json.loads(config_path.read_text()).get("fpl_entry_id") if config_path.exists() else None


def name(code) -> str:
    code = int(code)
    return info.at[code, "web_name"] if code in info.index else str(code)


def when(ts) -> str:
    return f"{pd.Timestamp(ts):%a %d %b, %H:%M} UTC"


# ---------------------------------------------------------------- the season so far
if len(done):
    total, avg_total = int(done["points"].sum()), int(done["fpl_average"].sum())
    beat = int((done["points"] > done["fpl_average"]).sum())
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Season points", f"{total}", f"{total - avg_total:+d} vs the average manager")
    c2.metric("Weeks above average", f"{beat} of {len(done)}", delta_color="off")
    best = done.loc[done["points"].idxmax()]
    c3.metric("Best week", f"{int(best['points'])}", f"GW{int(best['gw'])}", delta_color="off")
    c4.metric("Expected vs scored", f"{done['expected'].sum():.0f} → {total}", delta_color="off",
              help="What the model expected its picks to score, against what they scored. Picks chosen "
                   "for their high expected points tend to fall short: the optimizer's curse.")
    st.altair_chart(season_bars(weeks), width="stretch", theme=None)
    st.caption("Green bars: its points after auto-subs, captaincy and hits. Grey ticks: the average FPL "
               "manager. Circles: what it expected before the deadline.")
if entry_id:
    st.markdown(f"It also plays as a real FPL team: [official points and rank]"
                f"(https://fantasy.premierleague.com/entry/{entry_id}/history).")

# ---------------------------------------------------------------- pick a week
gws = list(weeks["gw"].astype(int))
gw = st.pills("Gameweek", gws, default=gws[-1], format_func=lambda g: f"GW{g}", key="watch_gw") or gws[-1]
row = weeks.set_index("gw").loc[gw]
idx = gws.index(gw)
week = picks[picks["gw"] == gw]
squad = week[week["role"] != "sold"].sort_values("slot")
starters = [int(p) for p in squad.loc[squad["role"] == "XI", "player_code"]]
bench = [int(p) for p in squad.loc[squad["role"] == "bench", "player_code"]]
bought = {int(p) for p in squad.loc[squad["bought"], "player_code"]}
sold = week[week["role"] == "sold"]
captain, vice = int(row["captain"]), int(row["vice_captain"])
deadline_passed = pd.Timestamp.now(tz="UTC") > pd.Timestamp(row["deadline"])

if row["finished"]:
    status = f"Finished: **{int(row['points'])} points**, against an average of {int(row['fpl_average'])}."
elif deadline_passed:
    status = "In play: the deadline has passed and the matches are on. Points come in when the gameweek ends."
else:
    status = (f"Early pick. The final decision comes about 3 hours before the deadline "
              f"({when(row['deadline'])}), with the latest team news." if row.get("stage") == "early"
              else f"Locked in. The deadline is {when(row['deadline'])}.")
st.markdown(f"## GW{gw}")
st.markdown(status)

# Pitch labels: points once the week is over, otherwise xP and the fixture.
came_on = {int(p) for p in squad.loc[(squad["role"] == "bench") & (squad["counted"] == True), "player_code"]}
went_off = {int(p) for p in squad.loc[(squad["role"] == "XI") & (squad["counted"] == False), "player_code"]}
if row["finished"]:
    sub = {int(r.player_code): f"{int(r.points)} pts|" + ("came on" if r.player_code in came_on else
                                                         "didn't play" if r.player_code in went_off else f"xP {r.xp:.1f}")
           for r in squad.itertuples()}
else:
    fixtures = fixture_labels(gw)
    sub = {int(r.player_code): f"{r.xp:.1f} xP|{fixtures.get(int(r.player_code), '')}" for r in squad.itertuples()}

left, right = st.columns([11, 9], gap="large")
with left:
    pitch([p for p in starters if p in info.index], [p for p in bench if p in info.index], captain, info,
          sub=sub, new=bought, title="Its team",
          subtitle="The captain's points count twice"
                   + (f"; −{4 * int(row['hits'])} for hits" if row["hits"] else "") + ".",
          key=f"watch_pitch_{gw}", predicted=None if row["finished"] else float(row["expected"]),
          scored=int(row["points"]) if row["finished"] else None)

with right:
    st.markdown("### How it decided")
    ahead = json.loads(row.get("plan_ahead") or "[]")
    # 1. What it knew
    bank_before = 100.0 if row["wildcard"] else float(weeks.loc[idx - 1, "bank"]) if idx else None
    hours = (pd.Timestamp(row["deadline"]) - pd.Timestamp(row["decided_at"])).total_seconds() / 3600
    knew = (f"**1. What it knew.** Predictions from data as of {when(row['xp_as_of'])}, "
            if row.get("xp_as_of") else "**1. What it knew.** ")
    knew += f"decided {hours:.0f} hours before the deadline. "
    knew += ("A new team with £100.0m to spend." if row["wildcard"] else
             f"£{bank_before:.1f}m in the bank and {int(row['free_transfers'])} free transfer"
             f"{'s' if row['free_transfers'] != 1 else ''}.")
    st.markdown(knew)

    # 2. Transfers, each out paired with the in of the same position (the squad shape is fixed)
    n_gws = int(row.get("horizon_gws") or 6)
    if row["wildcard"]:
        st.markdown(f"**2. Transfers.** A wildcard: it picked 15 players from £100m, looking {n_gws} "
                    "gameweeks ahead" + (" and planning the transfers it will make after this week"
                                         if ahead else "") + f", and kept £{row['bank']:.1f}m.")
    elif not len(bought):
        st.markdown(f"**2. Transfers.** None. No move added enough over the next {n_gws} gameweeks, so it "
                    f"saved the free transfer for later (up to five can be banked).")
    else:
        def by_pos(codes):
            return sorted(codes, key=lambda p: (ORDER.get(info.at[p, "position"], 9) if p in info.index else 9))
        xh = week.set_index("player_code")["xp_horizon"]
        lines = []
        for out, inn in zip(by_pos([int(p) for p in sold["player_code"]]), by_pos(sorted(bought))):
            gain = xh.get(inn, 0) - xh.get(out, 0)
            lines.append(f"- {name(out)} ({xh.get(out, 0):.1f} xP) → **{name(inn)}** ({xh.get(inn, 0):.1f} xP), "
                         f"{gain:+.1f}")
        st.markdown(f"**2. Transfers.** xP over the next {n_gws} gameweeks:\n" + "\n".join(lines))
        if row["hits"]:
            st.markdown(f"It paid **{int(row['hits'])} hit{'s' if row['hits'] > 1 else ''}** "
                        f"(−{4 * int(row['hits'])} points) because the planner expected the extra moves to "
                        f"earn more than that.")

    # 3. Captain
    options = json.loads(row.get("captain_options") or "[]")
    if options:
        others = ", ".join(f"{name(p)} ({x:.1f})" for p, x in options[1:])
        close = len(options) > 1 and options[0][1] - options[1][1] < 0.2
        st.markdown(f"**3. Captain.** {name(options[0][0])} ({options[0][1]:.1f} xP) ahead of {others}"
                    + (": almost a coin flip." if close else ".") + f" Vice-captain {name(vice)}, who takes "
                    "the armband if the captain doesn't play.")
    else:
        st.markdown(f"**3. Captain.** {name(captain)}, vice-captain {name(vice)}.")

    # 4. The plan ahead: the transfers it plans for later weeks, timed to each week's fixtures
    if ahead:
        steps = []
        for wk in ahead:
            if wk["buys"]:
                moves = ", ".join(f"{name(o)} → {name(i)}" for o, i in zip(wk["sells"], wk["buys"]))
                steps.append(f"- GW{wk['gw']}: {moves}" + (f" (−{4 * wk['hits']} hit)" if wk["hits"] else "")
                             + f", {wk['gain']:+.1f} xP from then on")
            else:
                steps.append(f"- GW{wk['gw']}: save the free transfer")
        st.markdown("**4. The plan ahead.** It plans the next weeks' transfers too, using each week's own "
                    "fixtures, so it can wait to buy a player until his good run starts. Only this week's "
                    "moves are made; next week it plans again with new predictions.\n" + "\n".join(steps))
    step = 5 if ahead else 4

    # 5. What happened
    if row["finished"]:
        cap = int(row["captain_played"])
        cap_pts = int(squad.set_index("player_code").at[cap, "points"]) * 2 if cap in set(squad["player_code"]) else 0
        result = (f"**{step}. What happened.** {int(row['points'])} points against {row['expected']:.1f} expected "
                  f"and an average of {int(row['fpl_average'])}. ")
        result += (f"{name(cap)} scored {cap_pts} as captain"
                   + (" (standing in for the captain, who didn't play)." if cap != captain else "."))
        if came_on:
            result += " Auto-subs: " + ", ".join(f"{name(o)} didn't play, {name(i)} came on"
                                                 for o, i in zip(sorted(went_off), sorted(came_on))) + "."
        st.markdown(result)
    else:
        st.markdown(f"**{step}. What happened.** Not yet: points come in after the last match of GW{gw}.")
    revised = json.loads(row.get("revised") or "{}")
    if revised:
        st.caption(f"Re-made before the deadline (first version {when(revised['first_decided_at'])}): "
                   f"{revised['reason']} The same algorithm was re-run, nothing was picked by hand, and "
                   "both versions are in the timestamped record.")
    st.caption(f"Decided {when(row['decided_at'])}. [Timestamped record]"
               f"({REPO}/commits/main/data/model_team/gw{gw:02d}.json)")

# ---------------------------------------------------------------- every week
st.divider()
st.markdown("### Every week")
log = weeks.sort_values("gw", ascending=False).assign(
    captain=lambda d: d["captain"].map(name),
    n_transfers=lambda d: [("Wildcard" if w else str(n)) for w, n in zip(d["wildcard"], d["n_transfers"])])
for col in ["points", "fpl_average", "fpl_highest"]:     # blank, not "None", until the GW finishes
    log[col] = pd.to_numeric(log[col], errors="coerce")
st.dataframe(log[["gw", "n_transfers", "hits", "captain", "expected", "points", "fpl_average", "fpl_highest"]],
             hide_index=True, width="stretch", column_config={
                 "gw": st.column_config.NumberColumn("GW", format="%d"), "n_transfers": "Transfers",
                 "hits": st.column_config.NumberColumn("Hits", format="%d"), "captain": "Captain",
                 "expected": st.column_config.NumberColumn("Expected", format="%.1f"),
                 "points": st.column_config.NumberColumn("Scored", format="%d"),
                 "fpl_average": st.column_config.NumberColumn("FPL average", format="%d"),
                 "fpl_highest": st.column_config.NumberColumn("Best manager", format="%d")})

with st.expander("The rules it plays by"):
    st.markdown(
        "- **No human edits.** An automatic job makes an early pick up to 48 hours before each deadline, "
        "then the final decision about 3 hours before it, after a fresh download of FPL's injury and "
        "availability news (most press conferences are done by then). If that late run fails, the early "
        "pick stands.\n"
        "- **First week: a wildcard** from £100m, like any new FPL team. After that: one free transfer a "
        "week, banking up to five, and −4 for each extra transfer, exactly as in FPL. The transfer planner "
        "looks six weeks ahead and makes only this week's moves.\n"
        "- **Scored like FPL:** a starter who doesn't play is replaced by the first bench player who did, "
        "if the formation stays legal; the captain doubles, or the vice-captain if the captain doesn't play.\n"
        "- **No chips yet.** Wildcards, free hits and bench boosts are a later addition.\n"
        "- **Locked at the deadline.** Each decision is saved publicly with a timestamp, so anyone can check "
        "it came before the matches. Before a deadline a decision can be re-made only by re-running the "
        "algorithm (never by hand); the page then says so and why, and both versions stay in the record.")
footer()
