import streamlit as st
from charts import METRICS, PREDICTORS, gap_bars, gap_table, trend_lines
from common import footer, table

from track_record import gap_interval

tr = table("track_record")
g = gap_interval(tr)
first, last = tr["gw"].min(), tr["gw"].max()

st.title("Track record")
st.markdown(
    f"Every finished gameweek of 2026-27 from GW{first} to GW{last}, scored the same way for three "
    "predictions, each made **before** the deadline: this model (v1), FPL's own expected points "
    "(`ep_next`, from our last snapshot before the deadline) and each player's last-5 average.")

metric = st.segmented_control(
    "Measure", list(METRICS), default="spearman", format_func=lambda m: METRICS[m][0], key="tr_metric") or "spearman"
wide = gap_table(tr, metric)
wins = int((wide["gap"] > 0).sum())

st.subheader(f"Ahead of FPL in {wins} of {len(wide)} gameweeks")
st.caption("Each bar is how much better this model did than FPL that week. The line at zero is FPL. "
           + ("The shaded band is the 95% interval for the average gap, resampling whole gameweeks."
              if metric == "spearman" else "For error, lower is better, so a bar above zero means less error."))
st.altair_chart(gap_bars(tr, metric, interval=g, height=280), width="stretch", theme=None)

st.subheader("All three predictions, week by week")
st.altair_chart(trend_lines(tr, metric, height=300), width="stretch", theme=None)

summary = (tr.groupby("predictor")[["spearman", "spearman_played", "mae"]].mean()
           .reindex(list(PREDICTORS)).rename(index=PREDICTORS))
summary["n"] = tr.groupby("predictor")["n"].sum().reindex(list(PREDICTORS)).values
st.dataframe(summary, width="stretch", column_config={
    "_index": st.column_config.TextColumn("Prediction"),
    "spearman": st.column_config.NumberColumn(METRICS["spearman"][0], format="%.3f"),
    "spearman_played": st.column_config.NumberColumn(METRICS["spearman_played"][0], format="%.3f"),
    "mae": st.column_config.NumberColumn(METRICS["mae"][0], format="%.3f"),
    "n": st.column_config.NumberColumn("Player-gameweeks", format="%d")})

with st.expander("Why these measures, and what they don't show"):
    st.markdown(
        "- **Ranking skill** is within-position Spearman: rank players inside each gameweek and "
        "position, then correlate with the real ranking. FPL decisions are rankings (who to pick, who "
        "to captain), and comparing a goalkeeper with a forward means nothing.\n"
        "- **The interval** resamples whole gameweeks, because players in the same week share team "
        "news and aren't independent.\n"
        "- **Past seasons tell a less flattering story.** On 2024-26 the archived FPL number "
        "(`fpl_xp`) ranks better than v1 (0.759 vs 0.720). When it was captured isn't documented, and "
        "this season FPL's number taken strictly before the deadline loses every week, so the archive "
        "probably saw late team news. That's an open question, not a proven win.\n"
        "- **Most of the ranking is who plays.** 52% of player-gameweeks are 0 minutes. Feeding v1 the "
        "real minutes (a deliberate leak, as a ceiling) lifts Spearman from 0.72 to 0.90, so a minutes "
        "model is the next thing to build.")

footer()
