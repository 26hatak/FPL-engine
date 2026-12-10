import re

import pandas as pd
import streamlit as st
from common import PROCESSED, fixture_labels, footer, player_info, track
from pitch import pitch

from fpl_sync import FplApiError, TeamNotFound, sync_team
from planner import HIT_COST, pair_moves, plan_for_team
from wildcard import load_inputs

st.title("Plan my transfers")
st.markdown(
    "Enter your FPL team ID and get the three best transfer plans for the next six gameweeks, with your "
    "team drawn before and after. Your squad, selling prices, bank and free transfers are read from FPL's "
    "public data: **read-only, no password**. You make the moves in the FPL app yourself.")


@st.cache_data(ttl=3600, show_spinner="Importing your team from FPL…")
def team(entry_id):
    return sync_team(entry_id, PROCESSED)


@st.cache_data(ttl=3600, show_spinner=False)
def inputs():
    return load_inputs(PROCESSED)


@st.cache_data(ttl=3600, show_spinner=False)
def plans(entry_id, horizon, n_options, no_hits, lock, ban):
    players, xp = inputs()
    return plan_for_team(team(entry_id), players, xp, horizon=horizon, n_options=n_options,
                         max_hits=0 if no_hits else None, lock=lock, ban=ban)


form_col, help_col = st.columns([2, 3], gap="large")
with form_col:
    with st.form("team_form", border=False):
        raw = st.text_input("Team ID or team URL", placeholder="e.g. 1234567")
        st.form_submit_button("Import my team", type="primary", icon=":material/download:")
with help_col:
    st.markdown(
        "**Where to find your team ID**\n\n"
        "1. Open the FPL website and go to **Points**.\n"
        "2. Copy the address: `fantasy.premierleague.com/entry/`**`1234567`**`/event/14`.\n"
        "3. Paste the whole address or just the number.")
match = re.search(r"entry/(\d+)", raw) or re.fullmatch(r"\s*(\d+)\s*", raw)
if not raw:
    footer()
    st.stop()
if not match:
    st.error("That doesn't look like a team ID: paste the number, or the URL of your team's points page.")
    st.stop()
entry_id = int(match.group(1))

try:
    t = team(entry_id)
except TeamNotFound:
    st.error(f"No FPL team with ID {entry_id}.")
    st.stop()
except FplApiError as exc:
    st.error(f"The FPL API didn't answer ({exc}). It's often busy around deadlines: try again in a minute.")
    st.stop()
track("team-import", event=True, key=str(entry_id))   # counts the import; the ID itself is never sent

info = player_info()
squad = t.to_frame().set_index("player_code")
squad["£ now"] = squad["current_price"] / 10
squad["£ sell"] = squad["selling_price"] / 10

st.subheader(t.team_name)
m1, m2, m3, m4 = st.columns(4)
m1.metric("Bank", f"£{t.bank / 10:.1f}m")
m2.metric(f"Free transfers for GW{t.next_gw}", t.free_transfers_left)
m3.metric("Squad selling value", f"£{squad['£ sell'].sum():.1f}m")
m4.metric("Chips left", len(t.chips_available), ", ".join(t.chips_available) or "none", delta_color="off")
for w in t.warnings:
    st.caption(f"Note: {w}")
with st.expander("Squad as imported"):
    st.dataframe(squad[["web_name", "position", "club", "£ now", "£ sell", "price_source"]]
                 .rename(columns={"web_name": "Player", "position": "Pos", "club": "Club",
                                  "price_source": "Purchase price from"}),
                 hide_index=True, width="stretch")
st.caption("Transfers made since the last deadline aren't public until the next one. "
           "If you've already made some, the plan starts from your squad before them.")

st.subheader("Options")
c1, c2, c3 = st.columns(3)
horizon = c1.slider("Gameweeks to plan", 3, 6, 6)
n_options = c2.slider("Alternatives", 1, 3, 3)
no_hits = c3.toggle("Free transfers only (no −4 hits)")
names = {p: r.web_name for p, r in squad.iterrows()}
all_names = {p: f"{r.web_name} ({r.club}, £{r.price:.1f}m)" for p, r in info.iterrows()}
l1, l2 = st.columns(2)
lock = l1.multiselect("Keep these players", list(names), format_func=names.get,
                      help="The model underrates premium players: lock the ones you trust.")
ban = l2.multiselect("Never buy", sorted(all_names, key=all_names.get), format_func=all_names.get)

# A button is only "clicked" on the run right after the click, and every widget change
# (like the Show switch below) reruns the page. So remember which request was made, and
# keep showing its results until any planning input changes.
request = (entry_id, horizon, n_options, no_hits, tuple(lock), tuple(ban))
if st.button("Plan transfers", type="primary"):
    st.session_state["plan_request"] = request
if st.session_state.get("plan_request") != request:
    footer()
    st.stop()

try:
    with st.spinner("Solving (a few seconds per option)…"):
        result = plans(entry_id, horizon, n_options, no_hits, tuple(lock), tuple(ban))
except ValueError as exc:
    st.error(str(exc))
    st.stop()
track("transfer-plan", event=True, key=repr(request))

pool, xp = result.players, result.xp_wide
gws = list(xp.columns)
label = {p: f"{info.at[p, 'web_name']} ({info.at[p, 'club']})" if p in info.index else str(p)
         for p in pool.index}
st.caption(f"Gains are in expected points over GW{gws[0]}–{gws[-1]} against making no transfers "
           f"({result.base:.1f}), later weeks discounted by 0.9 and −{HIT_COST} per hit. "
           "Options closer than a couple of points are effectively tied: pick on judgement.")

now = gws[0]
fixtures = fixture_labels(now)
sub = {p: f"{xp.at[p, now]:.1f} xP|{fixtures.get(p, '')}" for p in pool.index}


def show_team(plan, title, subtitle, new=()):
    xi = plan.starters[now]
    bench = sorted((p for p in plan.squads[now] if p not in xi),
                   key=lambda p: (pool.at[p, "position"] != "GK", -xp.at[p, now]))
    pitch(xi, bench, plan.captain[now], info, sub=sub, new=set(new), title=title, subtitle=subtitle,
          key="team_pitch")


def week_xp(plan):
    return xp.loc[plan.starters[now], now].sum() + xp.at[plan.captain[now], now]


choice = st.radio("Show", ["Current team"] + [f"Option {k}: {g:+.1f} xP" for k, g in
                                                enumerate(result.gains, 1)], horizontal=True)
left, right = st.columns([3, 2], gap="large")
if choice == "Current team":
    with left:
        show_team(result.current, f"{t.team_name}, GW{now} as it stands",
                  f"{week_xp(result.current):.1f} xP this week (best XI, captain doubled)")
    with right:
        st.markdown("**No transfers.** This is the model's best XI and captain from your current 15. "
                    "Pick an option above to see the team after its transfers.")
else:
    k = int(choice.split()[1].rstrip(":"))
    opt, gain = result.options[k - 1], result.gains[k - 1]
    with left:
        show_team(opt, f"Option {k}, GW{now}", f"{week_xp(opt):.1f} xP this week, "
                  f"{gain:+.1f} xP over GW{gws[0]}–{gws[-1]}", new=opt.buys[now])
    with right:
        moves = pair_moves(opt, now, pool)
        if moves:
            hit = f" (−{HIT_COST * opt.hits[now]} hit)" if opt.hits[now] else ""
            st.markdown(f"**This week (GW{now}){hit}**")
            st.dataframe(pd.DataFrame([{
                "Out": label[o], "In": label[i],
                "£ sell → buy": f"{squad.at[o, '£ sell']:.1f} → {pool.at[i, 'price'] / 10:.1f}",
                f"xP {gws[0]}–{gws[-1]}": f"{xp.loc[o].sum():.1f} → {xp.loc[i].sum():.1f}"}
                for o, i in moves]), hide_index=True, width="stretch")
        else:
            st.markdown(f"**This week (GW{now}):** no transfer. Roll it to next week.")
        st.markdown(f"**Bank after:** £{opt.bank[now] / 10:.1f}m. **Free transfers used:** "
                    f"{len(opt.buys[now]) - opt.hits[now]} of {opt.free_transfers[now]}")
        later = [f"GW{g}: " + ", ".join(f"{label[o]} → {label[i]}" for o, i in pair_moves(opt, g, pool))
                 + (f" (−{HIT_COST * opt.hits[g]})" if opt.hits[g] else "")
                 for g in gws[1:] if opt.buys[g]]
        if later:
            st.markdown("**Sketch of later weeks** (re-plan each week, don't commit to these):\n\n"
                        + "\n".join(f"- {x}" for x in later))

footer()
