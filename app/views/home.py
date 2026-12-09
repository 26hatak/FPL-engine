import streamlit as st
from charts import gap_bars
from common import fixture_labels, footer, player_info, table, wildcard_inputs, wildcard_plan
from pitch import pitch, strip

from track_record import gap_interval

st.title("FPL Engine")
st.html("""<div class="fe-hero"><p>Expected points for every Premier League player, and two optimizers that turn them into a squad and a
transfer plan. Rebuilt every morning from the FPL API.</p></div>""")

info = player_info()
players, xp = wildcard_inputs()
gw, end = xp.columns[0], xp.columns[-1]
plan, objective = wildcard_plan()
fixtures = fixture_labels(gw)
cost = players.loc[plan.squad, "price"].sum() / 10
week = xp.loc[plan.starters[gw], gw].sum() + xp.at[plan.captain[gw], gw]
tr = table("track_record")
g = gap_interval(tr)

left, right = st.columns([11, 9], gap="large")
with left:
    pitch(plan.starters[gw], [p for p in plan.squad if p not in plan.starters[gw]], plan.captain[gw], info,
          sub={p: f"{xp.at[p, gw]:.1f} xP|{fixtures.get(p, '')}" for p in plan.squad},
          title=f"Wildcard of the week, GW{gw}",
          subtitle=f"The best 15 from £100m for GW{gw}–{end}, picked by a mixed-integer program in under a "
                   f"second. £{cost:.1f}m spent, {week:.1f} xP this week with the captain's points doubled.",
          key="home_pitch")

with right:
    st.markdown("### It ranks players better than FPL does")
    st.markdown(
        f"Ahead of FPL's own prediction in **{g['wins']} of {g['gws']}** gameweeks this season, by "
        f"**{g['mean']:+.3f}** Spearman on average (95% interval {g['low']:+.3f} to {g['high']:+.3f}). "
        "Both predictions are taken before the deadline.")
    st.altair_chart(gap_bars(tr, "spearman", interval=g, height=230), width="stretch", theme=None)
    st.page_link("views/track_record.py", label="See the full track record", icon=":material/insights:")

    st.markdown(f"### Captain picks for GW{gw}")
    top = list(xp[gw].sort_values(ascending=False).index[:3])
    strip(top, info, {p: f"{xp.at[p, gw]:.1f} xP|{fixtures.get(p, '')}" for p in top}, captain=top[0],
          key="home_captains")
    st.page_link("views/my_team.py", label="Plan transfers for your own team", icon=":material/swap_horiz:")

st.divider()
st.markdown("### How it works")
s1, s2, s3 = st.columns(3, gap="large")
with s1:
    st.markdown("**1. Predict points in parts**")
    st.markdown(
        "Expected points are the sum of nine parts: appearance, goals, assists, clean sheet, saves, "
        "goals conceded, defensive contributions, bonus and cards. Each is a driver (chance of playing, "
        "goals per 90, chance of a clean sheet) times the points FPL awards, read from `scoring.yaml`, so a "
        "rule change is a config edit.")
with s2:
    st.markdown("**2. Pick the best squad**")
    st.markdown(
        "A mixed-integer program chooses 15 players and each week's XI and captain for the next six "
        "gameweeks, under every rule: budget, 2/5/5/3, three per club, a legal formation. Later weeks are "
        "discounted and the bench counts 10%. It beats a greedy points-per-£ pick.")
with s3:
    st.markdown("**3. Plan transfers for a real team**")
    st.markdown(
        "Enter any FPL team ID. The squad, selling prices, bank and free transfers are rebuilt from public "
        "data, then a second program plans six weeks of transfers: free transfers bank up to five, each "
        "extra one costs 4 points. Make this week's moves, then re-plan next week.")

with st.expander("The pipeline, end to end"):
    st.graphviz_chart("""
digraph {
  rankdir=LR; bgcolor="transparent";
  node [shape=box, style="rounded,filled", fillcolor="#FFFFFF", color="#C2C9C6", fontname="Helvetica",
        fontsize=11, fontcolor="#14213D"];
  edge [color="#8A96A8"];
  api [label="FPL API\\ndaily snapshot"]; past [label="Past seasons\\n(vaastav)"];
  raw [label="data/raw\\nnever edited"];
  pg [label="player_gw, player_fixture\\nfeatures frozen at\\neach deadline"];
  xp [label="1. xP model\\n9 parts per player\\nper gameweek", fillcolor="#E3F0E8", color="#1F7A4D"];
  wc [label="2. Wildcard optimizer", fillcolor="#E3F0E8", color="#1F7A4D"];
  pl [label="3. Transfer planner", fillcolor="#E3F0E8", color="#1F7A4D"];
  sync [label="Your team\\nread-only, by ID"]; tr [label="Track record\\nvs FPL"];
  api -> raw; past -> raw; raw -> pg -> xp; xp -> wc; xp -> pl; sync -> pl; pg -> tr; xp -> tr;
}""")

st.markdown("### Why you can trust the numbers")
st.markdown(
    "- **No peeking at the future.** Every feature for a gameweek uses only data from before its deadline, "
    "and automated tests change future outcomes to prove nothing earlier moves.\n"
    "- **A fair benchmark.** FPL's prediction comes from a snapshot before each deadline too, so neither "
    "side sees team news the other couldn't.\n"
    "- **The solver doesn't mark its own homework.** Every squad and transfer plan is re-checked against "
    "the rules by separate plain-Python code.\n"
    "- **Honest limits.** The model still underrates premium players (an extra £1m buys almost no extra "
    "xP), and a minutes model is next: knowing who plays would lift ranking skill from 0.72 to 0.90.")

footer()
