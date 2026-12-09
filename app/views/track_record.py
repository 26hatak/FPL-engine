import altair as alt
import streamlit as st
from common import footer, table

from track_record import gap_interval

st.title("Track record vs FPL")
st.markdown(
    "Every finished gameweek of 2026-27 since GW6 (the first with a snapshot before its deadline), "
    "scored the same way for three predictors, each known **before** the deadline:\n"
    "- **v1**: this model, rebuilt walk-forward from features frozen at each deadline\n"
    "- **ep_next**: FPL's own expected points, from our last daily snapshot before the deadline\n"
    "- **last5**: a player's average points over his previous 5 played gameweeks")

tr = table("track_record")
g = gap_interval(tr)
names = {"v1": "v1 (this model)", "ep_next": "FPL ep_next", "last5": "Last-5 average"}
tr = tr.assign(predictor=tr["predictor"].map(names))

c1, c2, c3 = st.columns(3)
c1.metric("v1 minus FPL, Spearman", f"{g['mean']:+.3f}")
c2.metric("Gameweeks v1 ranks better", f"{g['wins']} of {g['gws']}")
c3.metric("95% interval (bootstrap over GWs)", f"[{g['low']:+.3f}, {g['high']:+.3f}]")

metric = st.radio("Metric", ["spearman", "mae", "spearman_played"], horizontal=True,
                  format_func={"spearman": "Ranking (within-position Spearman, higher is better)",
                               "mae": "Error (MAE in points, lower is better)",
                               "spearman_played": "Ranking among players who played"}.get)
chart = (alt.Chart(tr).mark_line(point=True)
         .encode(x=alt.X("gw:O", title="Gameweek"),
                 y=alt.Y(f"{metric}:Q", title=None, scale=alt.Scale(zero=False)),
                 color=alt.Color("predictor:N", title=None,
                                 scale=alt.Scale(domain=list(names.values()),
                                                 range=["#2f7d4f", "#7b5ea7", "#a0a7b4"])),
                 tooltip=["gw", "predictor", alt.Tooltip(f"{metric}:Q", format=".3f"), "n"])
         .properties(height=340))
st.altair_chart(chart, width="stretch")

summary = (tr.groupby("predictor")[["spearman", "spearman_played", "mae"]].mean()
           .reindex(names.values())
           .rename(columns={"spearman": "Spearman", "spearman_played": "Spearman (played)", "mae": "MAE"}))
summary["Player-GWs"] = tr.groupby("predictor")["n"].sum()
st.dataframe(summary.style.format({"Spearman": "{:.3f}", "Spearman (played)": "{:.3f}", "MAE": "{:.3f}",
                                   "Player-GWs": "{:,}"}), width="stretch")

with st.expander("Why these metrics, and what they don't show"):
    st.markdown(
        "- **Within-position Spearman** ranks players inside each gameweek and position, then "
        "correlates with the actual ranking. FPL decisions are rankings (who to pick, who to captain), "
        "and comparing a goalkeeper with a forward is meaningless.\n"
        "- **The interval** resamples whole gameweeks, because players in the same week share team "
        "news and aren't independent.\n"
        "- **Past seasons tell a less flattering story.** On 2024-26 the archived FPL number "
        "(`fpl_xp`) ranks better than v1 (0.759 vs 0.720). Its capture time isn't documented, and "
        "on this season FPL's number taken strictly before the deadline loses every week, so the "
        "archive probably saw late team news. That's the open question, not a proven win.\n"
        "- **Most of the ranking is who plays.** 52% of player-gameweeks are 0 minutes. Feeding v1 "
        "the real minutes (a deliberate leak, as a ceiling) lifts Spearman from 0.72 to 0.90, "
        "so a minutes model is the next thing to build.")

footer()
