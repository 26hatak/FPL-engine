import altair as alt
import pandas as pd
import streamlit as st
from common import PROCESSED, POSITIONS, club_names, footer

from wildcard import check_plan, greedy_wildcard, load_inputs, score_plan, solve_wildcard

st.title("Wildcard optimizer")
st.markdown(
    "The best 15-man squad for the next 6 gameweeks from £100m, plus the starting XI and captain "
    "for each week. It's a mixed-integer program: binary variables for *in squad*, *starts* and "
    "*captain*, maximizing discounted expected points under every FPL squad rule.")


@st.cache_data(ttl=3600, show_spinner=False)
def inputs(source):
    return load_inputs(PROCESSED, source=source)


@st.cache_data(ttl=3600, show_spinner=False)
def solve(budget, source):
    players, xp = inputs(source)
    plan = solve_wildcard(players, xp, budget=budget)
    assert check_plan(plan, players, list(xp.columns), budget=budget) == []
    return plan, score_plan(plan, xp)


c1, c2 = st.columns([1, 2])
budget = c1.number_input("Budget (£m)", 80.0, 110.0, 100.0, 0.5)
source = c2.radio("xP model", ["xp_components", "xp"], horizontal=True,
                  format_func={"xp_components": "v1 (decomposed)", "xp": "v0 (last-5 baseline)"}.get)

with st.spinner("Solving…"):
    plan, objective = solve(int(round(budget * 10)), source)
players, xp = inputs(source)
first = xp.columns[0]
clubs = club_names()

sq = players.loc[plan.squad].copy()
sq["club"] = sq["team_code"].map(clubs)
sq["£m"] = sq["price"] / 10
sq[f"xP GW{first}–{xp.columns[-1]}"] = xp.loc[plan.squad].sum(axis=1)
sq[f"GW{first} role"] = ["Captain" if p == plan.captain[first] else
                         "Starts" if p in plan.starters[first] else "Bench" for p in sq.index]

m1, m2, m3 = st.columns(3)
m1.metric("Objective (discounted xP)", f"{objective:.1f}")
m2.metric("Squad cost", f"£{sq['£m'].sum():.1f}m", f"£{budget - sq['£m'].sum():.1f}m left", delta_color="off")
m3.metric(f"GW{first} captain", sq.at[plan.captain[first], "web_name"])

cols = st.columns(4)
for col, pos in zip(cols, POSITIONS):
    col.markdown(f"**{pos}**")
    part = sq[sq["position"] == pos].sort_values(f"xP GW{first}–{xp.columns[-1]}", ascending=False)
    col.dataframe(part[["web_name", "club", "£m", f"xP GW{first}–{xp.columns[-1]}", f"GW{first} role"]]
                  .rename(columns={"web_name": "Player", "club": "Club"}),
                  hide_index=True, width="stretch",
                  column_config={"£m": st.column_config.NumberColumn(format="%.1f"),
                                 f"xP GW{first}–{xp.columns[-1]}": st.column_config.NumberColumn(format="%.1f")})

st.subheader("Why not just pick the best value players?")
greedy = greedy_wildcard(players, xp, budget=int(round(budget * 10)))
g_score = score_plan(greedy, xp)
st.markdown(
    f"Taking players in order of xP per £m (while the rules allow) scores **{g_score:.1f}**, "
    f"against **{objective:.1f}** for the optimizer, and shares only "
    f"**{len(set(greedy.squad) & set(plan.squad))} of 15** players. Greedy ignores that the captain "
    "doubles one player (one premium can beat two mid-priced players), that bench points count only "
    "10% (so cheap bench players free money for the XI), and that the club limit and quotas tie the "
    "choices together.")

with st.expander("What is an extra £1m worth? (the budget's shadow price)"):
    budgets = [90.0, 92.5, 95.0, 97.5, 100.0, 102.5, 105.0]
    curve = pd.DataFrame({"Budget (£m)": budgets,
                          "Objective": [solve(int(b * 10), source)[1] for b in budgets]})
    st.altair_chart(alt.Chart(curve).mark_line(point=True).encode(
        x=alt.X("Budget (£m):Q", scale=alt.Scale(zero=False)),
        y=alt.Y("Objective:Q", scale=alt.Scale(zero=False))).properties(height=260),
        width="stretch")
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
