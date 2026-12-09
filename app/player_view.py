"""One player's full breakdown: a profile header, his xP split into parts per
gameweek, and the drivers each part is built from.

Shown in two places, from the same code: the Players page, and the dialog that
opens when someone clicks a player on any pitch (app/pitch.py).
"""
from html import escape

import pandas as pd
import streamlit as st
from charts import component_bars, component_rows
from common import club_names, player_info, table
from pitch import BADGE, PHOTO, SHIRT

PROFILE_CSS = """
<style>
.fpl-prof{display:flex;gap:20px;align-items:flex-end;border-radius:16px;padding:16px 20px 0;overflow:hidden;
  background:#14213D;color:#fff;font-variant-numeric:tabular-nums;position:relative}
.fpl-prof::before{content:"";position:absolute;inset:0;
  background:repeating-linear-gradient(90deg,rgba(255,255,255,.035) 0 40px,transparent 40px 80px)}
.fpl-prof img.ph{height:150px;position:relative;filter:drop-shadow(0 8px 10px rgba(0,0,0,.45))}
.fpl-prof .who{flex:1;padding-bottom:16px;position:relative}
.fpl-prof h3{margin:0;font:700 2.3rem/1 "Barlow Condensed",sans-serif;color:#fff}
.fpl-prof .meta{display:flex;align-items:center;gap:8px;color:#C9D3E3;margin:6px 0 12px}
.fpl-prof .meta img{width:24px;height:24px}
.fpl-stats{display:flex;flex-wrap:wrap;gap:6px}
.fpl-stat{background:rgba(255,255,255,.09);border-radius:8px;padding:5px 10px;min-width:70px}
.fpl-stat span{display:block;font-size:.72rem;color:#C9D3E3}
.fpl-stat b{font:700 1.3rem/1.15 "Barlow Condensed",sans-serif}
.fpl-news{margin-top:10px;font-size:.85rem;background:#F2B705;color:#14213D;display:inline-block;
  padding:2px 8px;border-radius:6px}
</style>
"""


def profile(code: int, info: pd.DataFrame, stats: list[tuple[str, str]]) -> None:
    """A header for one player: photo, club badge, name, and a row of stats."""
    r = info.loc[code]
    team = int(r["team_code"])
    shirt = SHIRT.format(team=team, gk="_1" if r["position"] == "GK" else "")
    news = f'<div class="fpl-news">{escape(str(r["news"]))}</div>' if r.get("news") else ""
    tiles = "".join(f'<div class="fpl-stat"><span>{escape(k)}</span><b>{escape(v)}</b></div>' for k, v in stats)
    position = {"GK": "Goalkeeper", "DEF": "Defender", "MID": "Midfielder", "FWD": "Forward"}[r["position"]]
    st.html(PROFILE_CSS + f"""
<div class="fpl-prof">
  <img class="ph" src="{PHOTO.format(code=int(code))}" onerror="this.onerror=null;this.src='{shirt}'" alt="">
  <div class="who"><h3>{escape(r["web_name"])}</h3>
    <div class="meta"><img src="{BADGE.format(team=team)}" alt="">{escape(str(r["club"]))}, {position}</div>
    <div class="fpl-stats">{tiles}</div>{news}</div>
</div>""", unsafe_allow_javascript=True)


def render_player(code: int, stacked: bool = False) -> None:
    """Everything about one player's prediction. stacked=True puts the chart above the table (dialogs)."""
    xp = table("xp_components")
    info = player_info()
    rows = xp[xp["player_code"] == code].sort_values("gw")
    if rows.empty or code not in info.index:
        st.info("This player has no prediction yet: he isn't in a current squad list.")
        return
    gws = list(rows["gw"])
    owned = pd.to_numeric(info.at[code, "selected_by_percent"], errors="coerce")
    profile(code, info, stats=[("Price", f"£{info.at[code, 'price']:.1f}m"),
                               (f"xP GW{gws[0]}", f"{rows['xp'].iloc[0]:.1f}"),
                               (f"xP next {len(gws)}", f"{rows['xp'].sum():.1f}"),
                               ("Chance he plays", f"{rows['p_play'].iloc[0]:.0%}"),
                               ("Owned by", f"{owned:.1f}%" if pd.notna(owned) else "–")])

    parts = component_rows(rows)
    share = parts.groupby("part")["points"].sum()
    top = share.idxmax()
    clubs = club_names()

    def fixture(r):
        if not len(r["opponent"]):
            return "no match"
        return " + ".join(f"{clubs.get(o, o)} ({'H' if h else 'A'})" for o, h in zip(r["opponent"], r["home"]))

    drivers = pd.DataFrame({
        "GW": rows["gw"], "Fixture": rows.apply(fixture, axis=1),
        "Plays": 100 * rows["p_play"], "60+ min": 100 * rows["p60"], "Exp. minutes": rows["exp_mins"],
        "Exp. goals": rows["lambda_g"], "Exp. assists": rows["lambda_a"], "Clean sheet": 100 * rows["p_cs"],
        "DefCon": 100 * rows["p_defcon"], "xP": rows["xp"]})
    pct = {c: st.column_config.ProgressColumn(c, format="%.0f%%", min_value=0, max_value=100, color="#1F7A4D")
           for c in ("Plays", "60+ min", "Clean sheet", "DefCon")}
    num = {c: st.column_config.NumberColumn(format="%.2f") for c in ("Exp. minutes", "Exp. goals", "Exp. assists")}
    num["Exp. minutes"] = st.column_config.NumberColumn(format="%.0f")
    num["xP"] = st.column_config.NumberColumn(format="%.1f")

    if stacked:
        chart_slot, table_slot = st.container(), st.container()
    else:
        chart_slot, table_slot = st.columns([3, 2], gap="large")
    with chart_slot:
        st.markdown(f"**Where his {rows['xp'].sum():.1f} xP come from**")
        st.altair_chart(component_bars(rows), width="stretch", theme=None)
        st.caption(f"{top} is his biggest source of points over these {len(gws)} gameweeks "
                   f"({share[top]:.1f} xP). Deductions (goals conceded, cards) sit below zero.")
    with table_slot:
        st.markdown("**What each part is built from**")
        st.dataframe(drivers, hide_index=True, width="stretch", column_config=pct | num)
        st.caption("Percentages are probabilities for each gameweek. The injury flag only changes the next "
                   "one; later weeks use his recent minutes.")


@st.dialog("Player details", width="large")
def player_dialog(code: int) -> None:
    render_player(code, stacked=True)
    st.page_link("views/players.py", label="Compare with every other player", icon=":material/person_search:")
