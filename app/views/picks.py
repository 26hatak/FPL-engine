"""Picks: popular, underrated, overrated and take-the-risk players for the next
6 gameweeks. Every rule lives in src/picks.py; this page only lays them out
and says each rule in words, from the same constants."""
import pandas as pd
import streamlit as st
from common import POSITIONS, footer, player_info, table
from pitch import strip
from player_view import player_dialog

import picks as pk


@st.cache_data(ttl=3600, show_spinner=False)
def picks_table() -> pd.DataFrame:
    return pk.picks_table(*(table(n) for n in ("xp_components", "players", "teams", "prices", "fixtures")))


tbl = picks_table()
info = player_info()
gw = tbl.attrs.get("gw", int(table("xp_components")["gw"].min()))
end = gw + pk.HORIZON - 1

st.title("Picks")
st.markdown(f"Four lists for GW{gw}–{end}: who everyone owns, who the model rates higher or lower than "
            "the crowd does, and who could pay off if you take a chance. Predicted points (xP) come from "
            "the same model as the rest of the site; ownership, prices and injury news are FPL's, from "
            "this morning. Click a row for the full breakdown.")

pos = st.pills("Position", POSITIONS, default=POSITIONS, selection_mode="multi", key="picks_pos") or POSITIONS
groups = pk.all_groups(tbl, positions=pos)

GROUPS = {  # key: (title, the rule in words, label on the headline card)
    "popular": ("Popular", "The most-owned players. *Overrated* marks the ones the model would swap out (see below).",
                "Most owned"),
    "underrated": ("Underrated",
                   f"Owned by fewer than {pk.UNDERRATED_MAX_OWNED:.0f}% of managers, fit, and predicted in the top "
                   f"{pk.UNDERRATED_TOP_SHARE:.0%} of their position over the next {pk.HORIZON} gameweeks. "
                   "Most predicted points per £m first.", "Underrated"),
    "overrated": ("Overrated",
                  f"Owned by at least {pk.OVERRATED_MIN_OWNED:.0f}%, while a fit player at the same position who "
                  f"costs at most £{pk.OVERRATED_PRICE_SLACK:.1f}m more is predicted at least "
                  f"{pk.OVERRATED_MIN_GAP:.0f} points more over {pk.HORIZON} gameweeks. Biggest gap first.",
                  "Overrated"),
    "risk": ("Take the risk",
             f"Owned by fewer than {pk.RISK_MAX_OWNED:.0f}%, fit or doubtful, with at least a "
             f"{pk.RISK_MIN_P_PLAY:.0%} chance of playing in GW{gw}. Ranked by points *if he plays*: the upside "
             f"you buy by taking the minutes or the ownership risk. *May not play* means under "
             f"{pk.NAILED_P_PLAY:.0%}; *easy fixtures* means one of the {pk.EASY_RUN_CLUBS} clubs with the lowest "
             f"average FPL difficulty over GW{gw}–{end} (ties included). Underrated players aren't repeated here.",
             "Take the risk"),
}

# The top player of each group, as cards (hover for the outlook, click for details).
heads = [(k, g.index[0]) for k, g in groups.items() if len(g)]
codes = list(dict.fromkeys(c for _, c in heads if c in info.index))
labels = {}
for k, c in heads:
    labels.setdefault(c, GROUPS[k][2])
if codes:
    strip(codes, info, {c: f"{tbl.at[c, 'xp_gw']:.1f} xP|{labels[c]}" for c in codes}, key="picks_strip")

num = st.column_config.NumberColumn
COMMON = {"name": "Player", "club": "Club", "position": "Pos",
          "price": num("Price", format="£%.1fm"),
          "owned": num("Owned", format="%.1f%%"),
          "xp_gw": num(f"xP GW{gw}", format="%.1f"),
          "xp6": num(f"xP GW{gw}–{end}", format="%.1f")}
COLUMNS = {
    "popular": (["name", "club", "position", "price", "owned", "xp6", "verdict"],
                {"verdict": "Model says"}),
    "underrated": (["name", "club", "position", "price", "owned", "xp6", "xp6_per_m", "fixture"],
                   {"xp6_per_m": num("xP per £m", format="%.2f"), "fixture": f"GW{gw}"}),
    "overrated": (["name", "club", "position", "price", "owned", "xp6", "instead", "alt_xp6", "gap"],
                  {"instead": "Instead", "alt_xp6": num("Their xP", format="%.1f"),
                   "gap": num("Gap", format="+%.1f")}),
    "risk": (["name", "club", "position", "price", "owned", "p_play", "xp6", "xp6_if_plays", "why"],
             {"p_play": st.column_config.ProgressColumn(f"Plays GW{gw}", format="%.0f%%", min_value=0,
                                                         max_value=100, color="#1F7A4D"),
              "xp6_if_plays": num("xP if he plays", format="%.1f"), "why": "Why it's a risk"}),
}


def shown(key: str, g: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """The group's table and its column settings. Only display text here: every number comes from src/picks.py."""
    g = g.copy()
    if key == "popular":
        g["verdict"] = ["Overrated" if o else (n if s != "a" else "") for o, n, s in
                        zip(g["overrated"], g["news"], g["status"])]
    if key == "overrated":
        g["instead"] = [f"{n} ({c}, £{p:.1f}m)" for n, c, p in zip(g["alt_name"], g["alt_club"], g["alt_price"])]
    if key == "risk":
        g["p_play"] = 100 * g["p_play"]
    cols, config = COLUMNS[key]
    return g[cols], COMMON | config


for key, (title, rule, _) in GROUPS.items():
    st.markdown(f"### {title}")
    st.caption(rule)
    g = groups[key]
    if g.empty:
        st.info("Nobody fits this rule at the chosen positions right now.")
        continue
    view, config = shown(key, g)
    # A selection is a row number, so a new position filter gets a fresh table: otherwise row 2 of
    # the old list would open whoever is row 2 of the new one.
    widget = f"picks_{key}_{'-'.join(pos)}"
    event = st.dataframe(view, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row",
                         key=widget, column_config=config)
    rows = event.selection.rows
    picked = int(g.index[rows[0]]) if rows else None
    if picked is not None and st.session_state.get(f"opened_{widget}") != picked:
        player_dialog(picked)                    # once per click, not on every rerun after it
    st.session_state[f"opened_{widget}"] = picked

st.caption("Picks are suggestions from predicted points, not advice. Predictions are averages: real scores are "
           "lumpy, and the model still underrates premium players (see the Wildcard page).")
footer()
