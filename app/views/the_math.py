"""Where the numbers come from: every formula behind the site, written out.

Each formula here is the one in the code (src/predict_components.py,
src/wildcard.py, src/planner.py, src/fpl_sync.py, src/track_record.py), and
the worked example recomputes a real player's parts from his published
drivers and checks them against the stored prediction.
"""
from math import factorial

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st
from charts import GREEN, INK, LAST5_GREY, SLATE, style
from common import ROOT, club_names, footer, player_info, table

from predict_components import PRIOR_90S, load_scoring
from wildcard import BENCH_WEIGHT, DELTA

scoring = load_scoring(ROOT / "scoring.yaml")
xp = table("xp_components")
info = player_info()
gw = int(xp["gw"].min())

st.title("Where the numbers come from")
st.markdown(
    "Every number on this site comes from the formulas on this page. Nothing is a black box: the "
    "expected points are a sum of parts you can check by hand, and the squads come from optimizers "
    "whose rules are written out below.")

tab_xp, tab_drivers, tab_opt, tab_eval = st.tabs(
    ["Expected points", "The drivers", "The optimizers", "Measuring it"])

# --------------------------------------------------------------------------- expected points
with tab_xp:
    st.markdown("### One sum of nine parts")
    st.markdown(
        "The model never predicts points directly. It predicts the **events** that score points, "
        "and multiplies each by what FPL awards for it (`scoring.yaml`, checked against the official "
        "rules). Per player, per fixture:")
    st.latex(r"""
\mathbb{E}[\text{pts}] =
\underbrace{1\cdot(p_{\text{play}}-p_{60}) + 2\,p_{60}}_{\text{appearance}}
+ \underbrace{G_{\text{pos}}\,\lambda_g\,\tfrac{\mathbb{E}[\text{mins}]}{90}}_{\text{goals}}
+ \underbrace{3\,\lambda_a\,\tfrac{\mathbb{E}[\text{mins}]}{90}}_{\text{assists}}
+ \underbrace{C_{\text{pos}}\,p_{60}\,P(\text{CS})}_{\text{clean sheet}}
""")
    st.latex(r"""
+ \underbrace{p_{60}\,\mathbb{E}\!\left[\lfloor S/3 \rfloor\right]}_{\text{saves (GK)}}
\;-\; \underbrace{p_{60}\,\mathbb{E}\!\left[\lfloor A/2 \rfloor\right]}_{\text{goals conceded (GK, DEF)}}
+ \underbrace{2\,p_{60}\,P(\text{DefCon})}_{\text{defensive contributions}}
+ \underbrace{\mathbb{E}[\text{bonus}]}_{\text{bonus}}
+ \underbrace{c_{\text{pos}}\,\tfrac{\mathbb{E}[\text{mins}]}{90}}_{\text{cards}}
""")
    g, c = scoring["goal"], scoring["clean_sheet"]
    st.markdown(
        f"$G_{{pos}}$ is the points per goal (GK {g['GK']}, DEF {g['DEF']}, MID {g['MID']}, FWD {g['FWD']}), "
        f"$C_{{pos}}$ the points for a clean sheet (GK {c['GK']}, DEF {c['DEF']}, MID {c['MID']}, FWD "
        f"{c['FWD']}). Clean sheets, saves, goals conceded and DefCon are multiplied by $p_{{60}}$ because "
        "FPL only awards them to players who last 60 minutes, and goals by expected minutes because you "
        "can only score while on the pitch.")
    st.markdown(
        "**Why split it up?** Each part has a driver a person can read and argue with "
        "($p_{60} = 0.4$ means rotation risk; $P(\\text{CS}) = 0.15$ means a tough fixture). A rule change "
        "is a config edit, not a retrain. And a better model later only changes how a driver is estimated, "
        "never the sum.")

    st.markdown(f"### Worked example: GW{gw}")
    week = xp[xp["gw"] == gw].set_index("player_code")
    week = week[week.index.isin(info.index)]
    choices = list(week.sort_values("xp", ascending=False).index)
    clubs = club_names()
    code = st.selectbox("Player", choices, key="math_player",
                        format_func=lambda p: f"{info.at[p, 'web_name']} ({info.at[p, 'club']}, "
                                              f"{info.at[p, 'position']})")
    r = week.loc[code]
    pos = r["position"]
    fixture = " + ".join(f"{clubs.get(o, o)} ({'home' if h else 'away'})" for o, h in zip(r["opponent"], r["home"]))
    st.markdown(f"**{info.at[code, 'web_name']}**, {pos}, against {fixture or 'nobody (blank gameweek)'}. "
                "His drivers, as published every morning:")
    d1, d2, d3, d4 = st.columns(4)
    d1.metric("Plays at all", f"{r['p_play']:.0%}")
    d2.metric("Plays 60+", f"{r['p60']:.0%}")
    d3.metric("Expected minutes", f"{r['exp_mins']:.0f}")
    d4.metric("Clean sheet chance", f"{r['p_cs']:.0%}")
    d5, d6, d7, d8 = st.columns(4)
    d5.metric("Goals per 90, this fixture", f"{r['lambda_g']:.2f}")
    d6.metric("Assists per 90, this fixture", f"{r['lambda_a']:.2f}")
    d7.metric("DefCon chance", f"{r['p_defcon']:.0%}" if pos != "GK" else "n/a")
    d8.metric("Expected points", f"{r['xp']:.2f}")

    if r["n_fixtures"] != 1:
        st.info("This is a blank or double gameweek, where the published drivers are averages over the "
                "fixtures, so the hand calculation below would not add up exactly. Pick another player.")
    else:
        m90 = r["exp_mins"] / 90
        rows = [
            ("Appearance", rf"1 \times ({r['p_play']:.2f} - {r['p60']:.2f}) + 2 \times {r['p60']:.2f}",
             (r["p_play"] - r["p60"]) + 2 * r["p60"], r["xp_appear"]),
            ("Goals", rf"{g[pos]} \times {r['lambda_g']:.3f} \times \tfrac{{{r['exp_mins']:.1f}}}{{90}}",
             g[pos] * r["lambda_g"] * m90, r["xp_goals"]),
            ("Assists", rf"3 \times {r['lambda_a']:.3f} \times \tfrac{{{r['exp_mins']:.1f}}}{{90}}",
             3 * r["lambda_a"] * m90, r["xp_assists"]),
            ("Clean sheet", rf"{c[pos]} \times {r['p60']:.2f} \times {r['p_cs']:.3f}",
             c[pos] * r["p60"] * r["p_cs"], r["xp_cs"]),
            ("DefCon", rf"2 \times {r['p60']:.2f} \times {r['p_defcon']:.3f}",
             2 * r["p60"] * r["p_defcon"], r["xp_defcon"]),
        ]
        st.markdown("**The parts you can recompute from the drivers above:**")
        for name, expr, mine, stored in rows:
            ok = abs(mine - stored) < 0.01
            a, b = st.columns([1, 4])
            a.markdown(f"**{name}**  \n{'✓ matches' if ok else '✗ differs'} the model ({stored:.2f})")
            b.latex(rf"{expr} = {mine:.2f}")
        rest = {"Saves": r["xp_saves"], "Goals conceded": r["xp_conceded"], "Bonus": r["xp_bonus"],
                "Cards": r["xp_cards"]}
        st.markdown(
            "**The parts that need inputs the site doesn't publish** (his save rate, the opponent's attack, "
            "the bonus regression, his position's card rate): "
            + ", ".join(f"{k} {v:+.2f}" for k, v in rest.items()) + ". How each is built is on the next tab.")
        total = sum(x for *_, x in rows) + sum(rest.values())
        st.latex(rf"\text{{Total}} = {' + '.join(f'{x:.2f}' for *_, x in rows)} "
                 rf"{' '.join(f'{v:+.2f}' for v in rest.values())} = {total:.2f}\ \text{{xP}}")

# --------------------------------------------------------------------------- drivers
with tab_drivers:
    st.markdown("### Will he play?")
    st.latex(r"""
p_{\text{play}} = a \cdot \frac{\#\{\text{last 5 matches with minutes}\}}{5}
\qquad p_{60} = a \cdot \frac{\#\{\text{last 5 with 60+ minutes}\}}{5}
\qquad \mathbb{E}[\text{mins}] = a \cdot \overline{\text{mins}}_{\,\text{last 5}}
""")
    st.markdown(
        "$a$ is FPL's *chance of playing next round* from the last daily snapshot before the deadline "
        "(1 with no news, 0 if he has left the club). The flag only speaks about the next gameweek, so "
        "later weeks use $a = 1$. This is the crudest part of the model and the most important: "
        "52% of player-gameweeks are 0 minutes, and knowing who plays would lift ranking skill from "
        "0.72 to 0.90. A logistic-regression minutes model is next.")

    st.markdown("### How good is he, really? Shrinkage")
    st.markdown(
        "A player with two goals in one match is not a two-goals-per-game player. Each per-90 rate "
        "(expected goals, expected assists, saves, defensive actions) over his last 10 gameweeks is "
        "pulled toward his position's average, by an amount that depends on how much he has played. "
        "This is the empirical-Bayes posterior mean of a Gamma–Poisson model:")
    st.latex(r"""
\hat{r} \;=\; \frac{\text{events} + m \cdot r_{\text{pos}}}{n_{90} + m}
\;=\; \underbrace{\frac{n_{90}}{n_{90}+m}}_{\text{weight on him}}\, r_{\text{him}}
\;+\; \underbrace{\frac{m}{n_{90}+m}}_{\text{weight on the prior}}\, r_{\text{pos}}
""")
    st.markdown(
        "$n_{90}$ is how many full matches he has played, $r_{pos}$ the position average (from all earlier "
        "gameweeks only) and $m$ how many matches of evidence the average is worth. $m$ was measured, not "
        "guessed: split each player's season into odd and even matches; the less his two halves agree "
        "(correlation $\\rho$), the more the stat is noise, and $m = n_{90} (1-\\rho)/\\rho$.")
    st.dataframe(pd.DataFrame(PRIOR_90S).T.rename(index={"xg": "Expected goals", "xa": "Expected assists",
                                                         "saves": "Saves", "defcon": "Defensive actions"}),
                 width="content", column_config={c: st.column_config.NumberColumn(c, format="%d")
                                                 for c in ["GK", "DEF", "MID", "FWD"]})
    st.caption("m in matches. A defender's expected goals are mostly set-piece noise (m = 28: his own rate "
               "needs a season to outweigh the average); defensive actions are very stable (m = 3).")

    st.markdown("**Try it:** a midfielder on a hot streak.")
    s1, s2, s3 = st.columns(3)
    own = s1.slider("His expected goals per 90", 0.0, 1.5, 0.80, 0.05)
    prior = s2.slider("Midfielders' average", 0.0, 0.5, 0.15, 0.01)
    mm = s3.slider("m (matches the average is worth)", 1, 30, PRIOR_90S["xg"]["MID"])
    n = np.arange(0, 31)
    demo = pd.DataFrame({"Matches played": n, "Estimate": (n * own + mm * prior) / (n + mm)})
    base = alt.Chart(demo).encode(x=alt.X("Matches played:Q", axis=alt.Axis(tickCount=7)))
    chart = alt.layer(
        alt.Chart(pd.DataFrame({"y": [own], "t": ["his own rate"]})).mark_rule(color=LAST5_GREY, strokeDash=[5, 4])
        .encode(y="y:Q"),
        alt.Chart(pd.DataFrame({"y": [prior], "t": ["position average"]})).mark_rule(color=LAST5_GREY, strokeDash=[5, 4])
        .encode(y="y:Q"),
        base.mark_line(color=GREEN, strokeWidth=2.5).encode(
            y=alt.Y("Estimate:Q", title="Expected goals per 90 used", scale=alt.Scale(domain=[0, max(own, prior) * 1.1 + 0.01])),
            tooltip=["Matches played", alt.Tooltip("Estimate:Q", format=".3f")]),
    ).properties(height=240)
    st.altair_chart(style(chart), width="stretch", theme=None)
    st.caption(f"After {mm} matches his own rate and the average count equally. The dashed lines are his "
               "raw rate (top) and the position average (bottom).")

    st.markdown("### Who is he playing? Fixture strength")
    st.latex(r"""
\lambda_g = \hat{r}_{xG} \cdot \frac{D_{\text{opp}}}{\bar{L}} \cdot h^{\pm 1}
\qquad
\lambda_{\text{against}} = \frac{A_{\text{opp}} \cdot D_{\text{own}}}{\bar{L}} \cdot h^{\mp 1}
\qquad
h = \sqrt{\frac{\text{home xG per match}}{\text{away xG per match}}}
""")
    st.markdown(
        "$A$ and $D$ are a team's expected goals for and against per match over its last 10 matches, "
        "shrunk toward the league average $\\bar L$ by 5 matches. A leaky opponent ($D_{opp} > \\bar L$) "
        "raises his goal rate; home advantage $h$ helps the home side and hurts the away side by the same "
        "factor. His own rate already reflects his own team, so only the opponent adjusts it. "
        "Everything is frozen at each deadline: built from earlier gameweeks only.")

    st.markdown("### Clean sheets, saves and goals conceded: Poisson")
    st.markdown(
        "Goals conceded in a match are modelled as Poisson with mean $\\lambda_{against}$, so the chance of "
        "conceding none is $P(\\text{CS}) = e^{-\\lambda_{against}}$. Saves and goals conceded score in steps "
        "(1 point per 3 saves, −1 per 2 conceded), and $\\mathbb{E}[\\lfloor X/3 \\rfloor] \\neq \\lambda/3$: "
        "two saves score nothing. So the model sums over the whole distribution:")
    st.latex(r"\mathbb{E}\left[\lfloor X/k \rfloor\right] = \sum_{j=0}^{\infty} \lfloor j/k \rfloor \, \frac{e^{-\lambda}\lambda^j}{j!}")
    lam = st.slider("Goals the opponent is expected to score (λ)", 0.2, 3.0, 1.2, 0.1)
    j = np.arange(0, 7)
    pmf = np.exp(-lam) * lam ** j / np.array([factorial(int(k)) for k in j])
    pois = pd.DataFrame({"Goals conceded": j, "Probability": pmf,
                         "kind": ["Clean sheet" if k == 0 else "Concedes" for k in j]})
    bars = alt.Chart(pois).mark_bar(size=28, cornerRadiusEnd=4).encode(
        x=alt.X("Goals conceded:O", axis=alt.Axis(labelAngle=0)),
        y=alt.Y("Probability:Q", axis=alt.Axis(format="%", tickCount=5), scale=alt.Scale(domain=[0, 0.85])),
        color=alt.Color("kind:N", scale=alt.Scale(domain=["Clean sheet", "Concedes"], range=[GREEN, LAST5_GREY]),
                        legend=None),
        tooltip=["Goals conceded", alt.Tooltip("Probability:Q", format=".1%")])
    text = alt.Chart(pois).mark_text(dy=-8, color=INK, fontSize=12).encode(
        x="Goals conceded:O", y="Probability:Q", text=alt.Text("Probability:Q", format=".0%"))
    st.altair_chart(style(alt.layer(bars, text).properties(height=230)), width="stretch", theme=None)
    st.caption(f"With λ = {lam:.1f}, the clean-sheet chance is e^(−{lam:.1f}) = {np.exp(-lam):.0%} (green bar), "
               f"and a defender who plays 60+ minutes expects {4 * np.exp(-lam):.2f} clean-sheet points.")

    st.markdown("### Defensive contributions, bonus and cards")
    dc = scoring["defensive_contribution"]["threshold"]
    st.markdown(
        f"- **DefCon:** 2 points for reaching {dc['DEF']} defensive actions (defenders) or {dc['MID']} "
        "(midfielders and forwards) in a match. With his shrunk rate $\\hat r$ per 90 as a Poisson mean, "
        "$P(\\text{DefCon}) = P(X \\geq \\text{threshold})$.\n"
        "- **Bonus:** a least-squares fit, with no intercept, of bonus points on [played 60+, played 1–59, "
        "goals, assists, clean sheet] over all earlier matches by position, then applied to his expected "
        "events. It's the crudest part; the 2026-27 bonus system changed, so it gets refit once this season "
        "has enough matches.\n"
        "- **Cards:** his position's card points per 90 minutes times his expected minutes.")

# --------------------------------------------------------------------------- optimizers
with tab_opt:
    st.markdown("### The wildcard: a mixed-integer program")
    st.markdown(
        "Binary variables: $x_i = 1$ if player $i$ is in the squad, $s_{i,t} = 1$ if he starts in "
        "gameweek $t$, $c_{i,t} = 1$ if he is captain. The solver (HiGHS, through PuLP) maximises")
    st.latex(rf"""
\max \sum_{{t=1}}^{{6}} \delta^{{\,t-1}} \sum_i \mathrm{{xp}}_{{i,t}}
\left( s_{{i,t}} + c_{{i,t}} + \varepsilon\,(x_i - s_{{i,t}}) \right)
\qquad \delta = {DELTA},\ \varepsilon = {BENCH_WEIGHT}
""")
    st.markdown("subject to")
    st.latex(r"""
\begin{aligned}
&\textstyle\sum_i \text{price}_i\, x_i \le \text{budget} &&\text{(money)}\\
&\textstyle\sum_{i \in \text{GK}} x_i = 2,\ \sum_{\text{DEF}} x_i = 5,\ \sum_{\text{MID}} x_i = 5,\ \sum_{\text{FWD}} x_i = 3 &&\text{(squad shape)}\\
&\textstyle\sum_{i \in \text{club}} x_i \le 3 \ \ \text{for every club} &&\text{(club limit)}\\
&\textstyle\sum_i s_{i,t} = 11,\ \ \text{GK} = 1,\ 3 \le \text{DEF} \le 5,\ 2 \le \text{MID} \le 5,\ 1 \le \text{FWD} \le 3 &&\text{(legal XI)}\\
&s_{i,t} \le x_i,\quad c_{i,t} \le s_{i,t},\quad \textstyle\sum_i c_{i,t} = 1 &&\text{(captain starts)}
\end{aligned}
""")
    st.markdown(
        f"- **Why $\\delta$:** a prediction six weeks out is less certain than one for this week, so later "
        f"weeks count {DELTA}× the week before.\n"
        f"- **Why $\\varepsilon$:** bench players only score when a starter doesn't play, so they count "
        f"{BENCH_WEIGHT:.0%}. That pushes money into the XI and leaves a cheap bench, as good managers do.\n"
        "- **Why not greedy?** Picking by points per £ misses that the captain doubles one player, that the "
        "bench barely counts and that the club limit ties choices together. The **Wildcard** page "
        "compares the two on today's predictions.\n"
        "- **The solver doesn't mark its own homework:** every squad is re-checked by separate plain-Python "
        "code (budget, shape, clubs, XI, captain), and the tests fail if it ever breaks a rule.")

    st.markdown("### The transfer planner: the same program, through time")
    st.markdown("Now the squad changes week by week. For every candidate player $i$ and gameweek $t$:")
    st.latex(r"""
\begin{aligned}
x_{i,t} &= x_{i,t-1} + \text{buy}_{i,t} - \text{sell}_{i,t} &&\text{(squad flow)}\\
\text{bank}_t &= \text{bank}_{t-1} + \textstyle\sum_i \text{sell price}_i\,\text{sell}_{i,t} - \sum_i \text{price}_i\,\text{buy}_{i,t} \;\ge 0 &&\text{(money flow)}\\
\textstyle\sum_i \text{buy}_{i,t} &= \text{free}_t + \text{hits}_t,\qquad \text{free}_t \le \text{FT}_t &&\text{(transfers)}\\
\text{FT}_{t+1} &\le \min\left(\text{FT}_t - \text{free}_t + 1,\ 5\right) &&\text{(free transfers bank up to 5)}
\end{aligned}
""")
    st.latex(r"\max\ \sum_t \delta^{\,t-1}\Big(\text{lineup points}_t - 4\,\text{hits}_t\Big)")
    st.markdown(
        "- **Selling price** follows FPL's rule: you keep half of any rise since you bought him, rounded "
        "down to £0.1m. In tenths of £m that is integer division, "
        "$\\text{sell} = \\text{buy} + \\lfloor (\\text{now} - \\text{buy})/2 \\rfloor$ for a rise, and the "
        "current price for a fall. Integers on purpose: floats would put 0.1 + 0.2 ≠ 0.3 right at the "
        "rounding boundaries.\n"
        "- **Three options, not one:** after solving, a *no-good cut* forbids that exact set of moves "
        "($\\sum_{\\text{chosen}} v - \\sum_{\\text{others}} v \\le |\\text{chosen}| - 1$) and the program "
        "is solved again, twice. Options within a couple of points are effectively a tie, so a person "
        "picks between them.\n"
        "- **Rolling horizon:** plan six weeks, make only this week's moves, re-plan next week with new "
        "information. It's rebalancing with transaction costs, the same problem as a portfolio.")

# --------------------------------------------------------------------------- evaluation
with tab_eval:
    st.markdown("### Ranking skill: within-position Spearman")
    st.latex(r"""
\rho \;=\; \frac{1}{|G|} \sum_{g \in G} \operatorname{corr}\!\Big(\operatorname{rank}(\widehat{\text{pts}}_g),\ \operatorname{rank}(\text{pts}_g)\Big),
\qquad g = (\text{gameweek},\ \text{position})
""")
    st.markdown(
        "Rank players inside each gameweek and position by the prediction and by the points they actually "
        "scored, correlate the two rankings, and average. FPL decisions are rankings (who to pick, who to "
        "captain), and comparing a goalkeeper with a forward means nothing, hence within position. "
        "1 is a perfect ranking, 0 is a coin toss.")

    st.markdown("### Average error: MAE")
    st.latex(r"\text{MAE} = \frac{1}{N}\sum_{j=1}^{N} \left| \widehat{\text{pts}}_j - \text{pts}_j \right|")
    st.markdown("In points per player per gameweek. Lower is better.")

    st.markdown("### Is the gap real? A bootstrap over gameweeks")
    st.latex(r"""
\Delta_t = \rho_t^{\text{v1}} - \rho_t^{\text{FPL}},\qquad
\bar\Delta^{*(b)} = \text{mean of a resample of } \{\Delta_t\} \text{ with replacement},\ b = 1..10{,}000
""")
    st.markdown(
        "The 95% interval is the 2.5th to 97.5th percentile of the 10,000 resampled means. Whole gameweeks "
        "are resampled, not players, because players in the same week share team news and aren't "
        "independent: resampling players would give a falsely narrow interval. "
        "See the **Track record** page for the result.")

    st.markdown("### No peeking at the future")
    st.markdown(
        "- **Walk-forward:** every prediction for gameweek $t$ is built only from gameweeks before $t$, "
        "including every estimated constant: team ratings, league average, home advantage, position "
        "averages, bonus coefficients. Each is summed per gameweek, accumulated and shifted by one week.\n"
        "- **A test that tries to cheat:** the tests change every future outcome and check that no earlier "
        "prediction moves.\n"
        "- **A fair opponent:** FPL's prediction (`ep_next`) is taken from our own snapshot before each "
        "deadline. FPL's archived numbers for past seasons may include late team news, which is why the "
        "site doesn't claim a win there.")

footer()
