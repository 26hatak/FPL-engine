import streamlit as st
from common import POSITIONS, footer, player_info, table
from player_view import render_player

st.title("Players")
st.markdown("Expected points for every player over the next six gameweeks. Click a row to see what a "
            "player's number is made of.")

xp = table("xp_components")
info = player_info()
gws = sorted(xp["gw"].unique())
wide = xp.pivot(index="player_code", columns="gw", values="xp")
board = info.join(wide.sum(axis=1).rename("xp_6"), how="inner").join(wide[gws[0]].rename("xp_next"))
board["xp_per_m"] = board["xp_6"] / board["price"]
board["form"] = [list(wide.loc[p]) for p in board.index]

f1, f2, f3 = st.columns([2, 2, 3])
pos = f1.pills("Position", POSITIONS, default=POSITIONS, selection_mode="multi")
max_price = f2.slider("Max price", 4.0, float(board["price"].max()), float(board["price"].max()), 0.5,
                      format="£%.1fm")
search = f3.text_input("Search by name", placeholder="e.g. Haaland")
view = board[board["position"].isin(pos or POSITIONS) & (board["price"] <= max_price)]
if search:
    view = view[view["web_name"].str.contains(search, case=False)]
view = view.sort_values("xp_6", ascending=False)

if view.empty:
    st.info("No player matches these filters. Widen the price or clear the search.")
    footer()
    st.stop()

top_xp = float(board["xp_6"].max())
event = st.dataframe(
    view[["web_name", "club", "position", "price", "xp_next", "form", "xp_6", "xp_per_m", "selected_by_percent",
          "news"]],
    hide_index=True, width="stretch", height=390, on_select="rerun", selection_mode="single-row",
    key="player_table",
    column_config={
        "web_name": "Player", "club": "Club", "position": "Pos",
        "price": st.column_config.NumberColumn("Price", format="£%.1fm"),
        "xp_next": st.column_config.NumberColumn(f"GW{gws[0]}", format="%.1f"),
        "form": st.column_config.BarChartColumn(f"GW{gws[0]}–{gws[-1]}", y_min=0, y_max=8, color="#1F7A4D"),
        "xp_6": st.column_config.ProgressColumn("xP, 6 GWs", format="%.1f", min_value=0, max_value=top_xp,
                                                color="#1F7A4D"),
        "xp_per_m": st.column_config.NumberColumn("xP per £m", format="%.2f"),
        "selected_by_percent": st.column_config.NumberColumn("Owned", format="%.1f%%"),
        "news": "News"})

picked = event.selection.rows
code = view.index[picked[0]] if picked else view.index[0]
st.divider()
render_player(int(code))
footer()
