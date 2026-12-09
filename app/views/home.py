import streamlit as st
from common import fixture_labels, footer, player_info, table, wildcard_inputs, wildcard_plan
from pitch import pitch, strip

from track_record import gap_interval

st.title("FPL Engine")
st.markdown("#### Expected points, a squad optimizer and a transfer planner for Fantasy Premier League, "
            "built on daily snapshots of the FPL API.")

info = player_info()
players, xp = wildcard_inputs()
gw = xp.columns[0]
plan, objective = wildcard_plan()
fixtures = fixture_labels(gw)
sub = {p: f"{xp.at[p, gw]:.1f} xP|{fixtures.get(p, '')}" for p in plan.squad}
cost = players.loc[plan.squad, "price"].sum() / 10

left, right = st.columns([3, 2], gap="large")
with left:
    pitch(plan.starters[gw], [p for p in plan.squad if p not in plan.starters[gw]], plan.captain[gw], info,
          sub=sub, title=f"Wildcard of the Week · GW{gw}",
          subtitle=f"£{cost:.1f}m squad · {xp.loc[plan.starters[gw], gw].sum() + xp.at[plan.captain[gw], gw]:.1f} "
                   f"xP this week (captain doubled)")
    st.caption(f"The optimizer's best 15 from £100m for GW{gw}–{xp.columns[-1]}, with this week's XI and "
               "captain. Hover a player for his price; ! = injury doubt. Change the budget or week on "
               "the **Wildcard optimizer** page.")

with right:
    tr = table("track_record")
    g = gap_interval(tr)
    mean = tr.groupby("predictor")[["spearman", "mae"]].mean()
    st.markdown("##### Better than FPL's own prediction")
    c1, c2 = st.columns(2)
    c1.metric("Ranking skill", f"{mean.at['v1', 'spearman']:.3f}",
              f"{mean.at['v1', 'spearman'] - mean.at['ep_next', 'spearman']:+.3f} vs FPL")
    c2.metric("Gameweeks won", f"{g['wins']} / {g['gws']}", f"GW{tr['gw'].min()}–{tr['gw'].max()}",
              delta_color="off")
    c3, c4 = st.columns(2)
    c3.metric("Avg error (pts)", f"{mean.at['v1', 'mae']:.2f}",
              f"{mean.at['v1', 'mae'] - mean.at['ep_next', 'mae']:+.2f} vs FPL", delta_color="inverse")
    c4.metric("Wildcard solve", "< 1 s", "674 players", delta_color="off")
    st.caption("Against FPL's `ep_next` as it stood before each deadline. See **Track record**.")

    st.markdown(f"##### Captain picks · GW{gw}")
    top = xp[gw].sort_values(ascending=False).index[:3]
    strip(list(top), info, {p: f"{xp.at[p, gw]:.1f} xP|{fixtures.get(p, '')}" for p in top}, captain=top[0])
    st.page_link("views/players.py", label="Why? See any player's xP broken down", icon="🔎")
    st.page_link("views/my_team.py", label="Plan transfers for your own team", icon="🔁")

st.subheader("How the pieces fit")
st.graphviz_chart("""
digraph {
  rankdir=LR; bgcolor="transparent";
  node [shape=box, style="rounded,filled", fillcolor="#eef2f7", color="#9aa8ba", fontname="Helvetica", fontsize=11];
  edge [color="#7b8794"];
  api [label="FPL API\\n(daily snapshot,\\nGitHub Actions)"];
  past [label="Past seasons\\n(vaastav)"];
  raw [label="data/raw\\n(immutable)", fillcolor="#f6f1e7"];
  pg [label="player_gw / player_fixture\\nfeatures frozen at\\neach deadline"];
  xp [label="1. xP model\\n9 scoring components\\nper player per GW", fillcolor="#e3f1e6"];
  wc [label="2. Wildcard MILP\\nbest 15 + XI + captain", fillcolor="#e3f1e6"];
  pl [label="3. Transfer planner\\nMILP over 6 GWs\\nhits, free transfers", fillcolor="#e3f1e6"];
  sync [label="Your team\\n(read-only by ID)"];
  tr [label="Track record\\nvs FPL ep_next"];
  api -> raw; past -> raw; raw -> pg -> xp; xp -> wc; xp -> pl; sync -> pl; pg -> tr; xp -> tr;
}
""")

s1, s2, s3 = st.columns(3)
with s1:
    st.markdown("**1. Predict points in pieces**")
    st.markdown(
        "Expected points are the sum of 9 parts: appearance, goals, assists, clean sheet, saves, "
        "goals conceded, defensive contributions, bonus and cards. Each part is a driver "
        "(chance of playing, goals per 90, chance of a clean sheet…) times the points FPL awards for it, "
        "read from `scoring.yaml`. A rule change is a config edit, not a retrain.")
with s2:
    st.markdown("**2. Pick the best squad**")
    st.markdown(
        "A mixed-integer program chooses 15 players, the XI and the captain for each of the next "
        "6 gameweeks: budget, 2/5/5/3, at most 3 per club, a legal formation. Later weeks are "
        "discounted (δ = 0.9) and bench points count 10%. It beats a greedy points-per-£ pick "
        "and solves in under a second.")
with s3:
    st.markdown("**3. Plan transfers for a real team**")
    st.markdown(
        "Enter any FPL team ID. The squad, selling prices, bank and free transfers are rebuilt from "
        "public data, then a second MILP plans 4–6 weeks of transfers: free transfers bank up to 5, "
        "each extra costs 4 points. You make only this week's moves, then re-plan.")

st.subheader("What makes it trustworthy")
st.markdown(
    "- **No peeking at the future.** Every feature for a gameweek uses only data from before its "
    "deadline, and automated tests change future outcomes to prove nothing earlier moves.\n"
    "- **A fair benchmark.** FPL's prediction is taken from a snapshot before each deadline too, "
    "so neither side sees team news the other couldn't.\n"
    "- **The solver doesn't mark its own homework.** Every squad and transfer plan is re-checked "
    "against the rules by separate plain-Python code.\n"
    "- **Honest limits.** The model still underrates premium players (an extra £1m of budget buys "
    "almost no extra xP), and a minutes model is the next step: knowing who plays would lift ranking "
    "skill from 0.72 to 0.90 on past seasons.")

footer()
