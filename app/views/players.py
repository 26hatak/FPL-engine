import altair as alt
import pandas as pd
import streamlit as st
from common import COMPONENTS, POSITIONS, club_names, footer, player_info, table
from pitch import profile

st.title("Player xP")
st.markdown("Expected points for every player over the next 6 gameweeks. "
            "Pick a player to see what his number is made of.")

xp = table("xp_components")
info = player_info()
gws = sorted(xp["gw"].unique())
wide = xp.pivot(index="player_code", columns="gw", values="xp")
board = info.join(wide.sum(axis=1).rename("xp_6"), how="inner").join(
    wide[gws[0]].rename("xp_next"))
board["xp_per_m"] = board["xp_6"] / board["price"]

f1, f2, f3 = st.columns([2, 2, 3])
pos = f1.multiselect("Position", POSITIONS, default=POSITIONS)
max_price = f2.slider("Max price (£m)", 4.0, float(board["price"].max()), float(board["price"].max()), 0.5)
search = f3.text_input("Search name")
view = board[board["position"].isin(pos) & (board["price"] <= max_price)]
if search:
    view = view[view["web_name"].str.contains(search, case=False)]
view = view.sort_values("xp_6", ascending=False)

st.dataframe(
    view[["web_name", "club", "position", "price", "xp_next", "xp_6", "xp_per_m", "selected_by_percent", "news"]]
    .rename(columns={"web_name": "Player", "club": "Club", "position": "Pos", "price": "£m",
                     "xp_next": f"xP GW{gws[0]}", "xp_6": f"xP GW{gws[0]}–{gws[-1]}",
                     "xp_per_m": "xP per £m", "selected_by_percent": "Owned %", "news": "News"}),
    hide_index=True, width="stretch", height=380,
    column_config={"£m": st.column_config.NumberColumn(format="%.1f"),
                   f"xP GW{gws[0]}": st.column_config.NumberColumn(format="%.2f"),
                   f"xP GW{gws[0]}–{gws[-1]}": st.column_config.NumberColumn(format="%.1f"),
                   "xP per £m": st.column_config.NumberColumn(format="%.2f")})

st.subheader("Why is his xP what it is?")
labels = {p: f"{r.web_name} ({r.club}, {r.position}, £{r.price:.1f}m)" for p, r in view.iterrows()}
if not labels:
    st.info("No player matches the filters.")
    st.stop()
code = st.selectbox("Player", list(labels), format_func=labels.get)
rows = xp[xp["player_code"] == code].sort_values("gw")
clubs = club_names()
profile(code, info, stats=[("Price", f"£{info.at[code, 'price']:.1f}m"),
                           (f"xP GW{gws[0]}", f"{rows['xp'].iloc[0]:.1f}"),
                           (f"xP GW{gws[0]}–{gws[-1]}", f"{rows['xp'].sum():.1f}"),
                           ("P(plays)", f"{rows['p_play'].iloc[0]:.0%}"),
                           ("Owned", f"{float(info.at[code, 'selected_by_percent']):.1f}%")])

parts = rows.melt(id_vars="gw", value_vars=list(COMPONENTS), var_name="component", value_name="points")
parts["component"] = parts["component"].map(COMPONENTS)
parts = parts[parts["points"].abs() > 0.005]
bars = (alt.Chart(parts).mark_bar()
        .encode(x=alt.X("gw:O", title="Gameweek"), y=alt.Y("sum(points):Q", title="Expected points"),
                color=alt.Color("component:N", title=None, sort=list(COMPONENTS.values())),
                order=alt.Order("component:N"),
                tooltip=["gw", "component", alt.Tooltip("points:Q", format=".2f")])
        .properties(height=320))
totals = alt.Chart(rows[["gw", "xp"]]).mark_text(dy=-8, fontWeight="bold").encode(
    x="gw:O", y="xp:Q", text=alt.Text("xp:Q", format=".1f"))

left, right = st.columns([3, 2])
left.altair_chart(bars + totals, width="stretch")

share = rows[list(COMPONENTS)].sum()
top = share.idxmax()
left.caption(f"Over the 6 gameweeks, **{COMPONENTS[top]}** is his biggest source of points "
             f"({share[top]:.1f} of {rows['xp'].sum():.1f}). Negative parts (goals conceded, cards) "
             "sit below zero.")


def fixture(r):
    if not len(r["opponent"]):
        return "no match"
    return " + ".join(f"{clubs.get(o, o)} ({'H' if h else 'A'})" for o, h in zip(r["opponent"], r["home"]))


drivers = pd.DataFrame({
    "GW": rows["gw"], "Fixture": rows.apply(fixture, axis=1),
    "P(plays)": rows["p_play"], "P(60+ min)": rows["p60"], "Exp. minutes": rows["exp_mins"],
    "Exp. goals": rows["lambda_g"], "Exp. assists": rows["lambda_a"], "P(clean sheet)": rows["p_cs"],
    "P(DefCon)": rows["p_defcon"], "xP": rows["xp"]})
right.markdown("**Drivers** (what the components are built from)")
right.dataframe(drivers, hide_index=True, width="stretch", column_config={
    c: st.column_config.NumberColumn(format="%.2f") for c in drivers.columns if c not in ("GW", "Fixture")})
right.caption("P(plays) uses his recent minutes; the injury flag only applies to the next gameweek.")

footer()
