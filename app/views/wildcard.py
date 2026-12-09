import altair as alt
import pandas as pd
import streamlit as st
from common import POSITIONS, club_names, fixture_labels, footer, player_info, wildcard_inputs, wildcard_plan
from pitch import pitch

from wildcard import greedy_wildcard, score_plan

st.title("Wildcard optimizer")
st.markdown(
    "The best 15 for the next 6 gameweeks, plus the XI and captain for each week. A mixed-integer "
    "program with binary variables for *in squad*, *starts* and *captain*, maximizing discounted "
    "expected points under every FPL rule.")

c1, c2 = st.columns([1, 2])
budget = c1.number_input("Budget (£m)", 80.0, 110.0, 100.0, 0.5)
source = c2.radio("xP model", ["xp_components", "xp"], horizontal=True,
                  format_func={"xp_components": "v1 (decomposed)", "xp": "v0 (last-5 baseline)"}.get)
players, xp = wildcard_inputs(source)
plan, objective = wildcard_plan(int(round(budget * 10)), source)
gws = list(xp.columns)
gw = st.segmented_control("Gameweek", gws, default=gws[0], format_func=lambda g: f"GW{g}") or gws[0]

info = player_info()
fixtures = fixture_labels(gw)
xi, bench = plan.starters[gw], [p for p in plan.squad if p not in plan.starters[gw]]
bench.sort(key=lambda p: (players.at[p, "position"] != "GK", -xp.at[p, gw]))
formation = "-".join(str(sum(players.at[p, "position"] == pos for p in xi)) for pos in POSITIONS[1:])
cost = players.loc[plan.squad, "price"].sum() / 10

left, right = st.columns([3, 2], gap="large")
with left:
    pitch(xi, bench, plan.captain[gw], info,
          sub={p: f"{xp.at[p, gw]:.1f} xP|{fixtures.get(p, '')}" for p in plan.squad},
          title=f"GW{gw} · {formation}",
          subtitle=f"{xp.loc[xi, gw].sum() + xp.at[plan.captain[gw], gw]:.1f} xP this week (captain doubled)")
with right:
    m1, m2 = st.columns(2)
    m1.metric("Objective", f"{objective:.1f}", "discounted xP, 6 GWs", delta_color="off")
    m2.metric("Squad cost", f"£{cost:.1f}m", f"£{budget - cost:.1f}m left", delta_color="off")
    st.markdown("**Captain each week**")
    caps = pd.DataFrame({"GW": gws, "Captain": [info.at[plan.captain[g], "web_name"] for g in gws],
                         "xP": [xp.at[plan.captain[g], g] for g in gws],
                         "Fixture": [fixture_labels(g).get(plan.captain[g], "") for g in gws]})
    st.dataframe(caps, hide_index=True, width="stretch",
                 column_config={"xP": st.column_config.NumberColumn(format="%.1f")})
    greedy = greedy_wildcard(players, xp, budget=int(round(budget * 10)))
    g_score = score_plan(greedy, xp)
    st.markdown(
        f"**vs a greedy pick:** taking players by xP per £m scores **{g_score:.1f}** "
        f"against **{objective:.1f}**, with only {len(set(greedy.squad) & set(plan.squad))} of 15 "
        "players in common. Greedy misses that the captain doubles one player, that bench points "
        "count only 10% (cheap bench, premium XI) and that the club limit ties choices together.")

with st.expander("Squad table"):
    sq = players.loc[plan.squad].copy()
    sq["Club"] = sq["team_code"].map(club_names())
    sq["£m"] = sq["price"] / 10
    sq[f"xP GW{gws[0]}–{gws[-1]}"] = xp.loc[plan.squad].sum(axis=1)
    order = {pos: k for k, pos in enumerate(POSITIONS)}
    sq = sq.sort_values(["position", f"xP GW{gws[0]}–{gws[-1]}"],
                        key=lambda s: s.map(order) if s.name == "position" else -s)
    st.dataframe(sq[["web_name", "position", "Club", "£m", f"xP GW{gws[0]}–{gws[-1]}"]]
                 .rename(columns={"web_name": "Player", "position": "Pos"}), hide_index=True, width="stretch",
                 column_config={"£m": st.column_config.NumberColumn(format="%.1f"),
                                f"xP GW{gws[0]}–{gws[-1]}": st.column_config.NumberColumn(format="%.1f")})

with st.expander("What is an extra £1m worth? (the budget's shadow price)"):
    budgets = [90.0, 92.5, 95.0, 97.5, 100.0, 102.5, 105.0]
    curve = pd.DataFrame({"Budget (£m)": budgets,
                          "Objective": [wildcard_plan(int(b * 10), source)[1] for b in budgets]})
    st.altair_chart(alt.Chart(curve).mark_line(point=True).encode(
        x=alt.X("Budget (£m):Q", scale=alt.Scale(zero=False)),
        y=alt.Y("Objective:Q", scale=alt.Scale(zero=False))).properties(height=260), width="stretch")
    per_m = (curve["Objective"].iloc[-1] - curve["Objective"].iloc[-3]) / (budgets[-1] - budgets[-3])
    st.markdown(
        "Re-solving at different budgets shows how much xP more money buys. In real FPL money is "
        "always the limit, because premium players are worth their price, so the curve should keep "
        f"rising. Between £100m and £105m an extra £1m buys **{per_m:.2f} xP** here.")
    if per_m < 0.2:
        st.markdown(
            "That flat end means the model doesn't predict premiums to outscore cheaper players by "
            "enough: a finding about the **model**, found with the **optimizer**. Model improvements "
            "should make this curve keep rising.")

st.caption("The objective is the optimizer's own score in xP: a squad picked because its xP is high "
           "tends to have been overrated (the optimizer's curse). It's judged on real points, never on this.")
footer()
