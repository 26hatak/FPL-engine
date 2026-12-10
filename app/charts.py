"""Every chart on the site, styled one way (the dataviz skill's method).

Forms, chosen by the job each chart does:
- gap_bars: "did we beat FPL?" is a delta to a baseline, so a diverging bar per
  gameweek with FPL as the zero line, plus the 95% interval as a band.
- trend_lines: three predictors over time, but v1 is the point, so emphasis:
  v1 in pitch green, FPL and last-5 in grey (last-5 dashed), labelled at the line end.
- component_bars: one whole (xP) split into parts per gameweek, so stacked bars in
  the validated 8-colour order (CVD-checked with the skill's validator; the 4 light
  hues under 3:1 contrast are relieved by tooltips and the drivers table).
- budget_curve: a single series, so one hue and the current budget marked.

Thin marks, 4px rounded data ends, a 2px surface gap between stacked segments,
recessive grid and axes, text in text colours, never series colours.
"""
import altair as alt
import pandas as pd

GREEN, INK, SLATE, FPL_GREY, LAST5_GREY = "#1F7A4D", "#14213D", "#4A5873", "#5F6B7D", "#A3ADBA"
SURFACE, GRID, AXIS = "#F5F7F6", "#E1E7E4", "#C2C9C6"
NEGATIVE = "#D64545"

# The skill's reference categorical order (validated: worst adjacent CVD ΔE 11.8, normal 20.5).
PARTS = {"Appearance": "#257de0", "Goals": "#f47230", "Assists": "#00b894", "Clean sheet": "#f2a600",
         "Saves": "#ee7fac", "DefCon": "#008a17", "Bonus": "#6a4ce2", "Deductions": "#ec4647"}
PART_COLUMNS = {"xp_appear": "Appearance", "xp_goals": "Goals", "xp_assists": "Assists", "xp_cs": "Clean sheet",
                "xp_saves": "Saves", "xp_defcon": "DefCon", "xp_bonus": "Bonus",
                "xp_conceded": "Deductions", "xp_cards": "Deductions"}

PREDICTORS = {"v1": "This model (v1)", "ep_next": "FPL's prediction", "last5": "Last-5 average"}
METRICS = {"spearman": ("Ranking skill (Spearman)", True), "mae": ("Average error, points", False),
           "spearman_played": ("Ranking skill, players who played", True)}


def style(chart: alt.TopLevelMixin) -> alt.TopLevelMixin:
    return (chart.configure(font="Barlow", background="transparent")
            .configure_view(stroke=None)
            .configure_axis(labelColor=SLATE, titleColor=SLATE, labelFontSize=12, titleFontSize=12,
                            titleFontWeight=500, gridColor=GRID, domainColor=AXIS, tickColor=AXIS,
                            labelFont="Barlow", titleFont="Barlow")
            .configure_axisX(grid=False)
            .configure_legend(labelColor=SLATE, titleColor=SLATE, labelFontSize=12, symbolType="circle",
                              orient="bottom", direction="horizontal", columns=4, labelFont="Barlow")
            .configure_title(font="Barlow Condensed", fontSize=18, fontWeight=700, color=INK, anchor="start"))


def gap_table(tr: pd.DataFrame, metric: str) -> pd.DataFrame:
    """Per gameweek: v1, FPL, and the gap oriented so that positive = v1 better."""
    wide = tr.pivot(index="gw", columns="predictor", values=metric).reset_index()
    higher_better = METRICS[metric][1]
    wide["gap"] = (wide["v1"] - wide["ep_next"]) if higher_better else (wide["ep_next"] - wide["v1"])
    wide["result"] = wide["gap"].map(lambda g: "v1 better" if g > 0 else "FPL better")
    return wide


def gap_bars(tr: pd.DataFrame, metric: str = "spearman", interval: dict | None = None,
             height: int = 240) -> alt.TopLevelMixin:
    wide = gap_table(tr, metric)
    label = METRICS[metric][0]
    base = alt.Chart(wide).encode(x=alt.X("gw:O", title="Gameweek", axis=alt.Axis(labelAngle=0)))
    tooltip = [alt.Tooltip("gw:O", title="Gameweek"),
               alt.Tooltip("v1:Q", title="This model", format=".3f"),
               alt.Tooltip("ep_next:Q", title="FPL", format=".3f"),
               alt.Tooltip("gap:Q", title="Ahead by", format="+.3f")]
    bars = base.mark_bar(size=22, cornerRadiusEnd=4).encode(
        y=alt.Y("gap:Q", title=f"{label}, minus FPL's", axis=alt.Axis(format="+.2f", tickCount=5)),
        color=alt.Color("result:N", scale=alt.Scale(domain=["v1 better", "FPL better"], range=[GREEN, NEGATIVE]),
                        legend=None),
        tooltip=tooltip)
    values = base.mark_text(dy=-8, fontSize=11, color=SLATE).encode(
        y="gap:Q", text=alt.Text("gap:Q", format="+.3f"))
    zero = alt.Chart(pd.DataFrame({"y": [0]}))
    layers = [bars, values, zero.mark_rule(color=INK, strokeWidth=1.5).encode(y="y:Q")]
    if interval and metric == "spearman":
        band = pd.DataFrame({"low": [interval["low"]], "high": [interval["high"]], "mean": [interval["mean"]],
                             "t": [f"average {interval['mean']:+.3f}, 95% interval"]})
        layers.insert(0, alt.Chart(band).mark_rect(color=GREEN, opacity=0.10).encode(y="low:Q", y2="high:Q"))
        layers.insert(1, alt.Chart(band).mark_rule(color=GREEN, strokeDash=[4, 3], strokeWidth=1.5)
                      .encode(y="mean:Q"))
    return style(alt.layer(*layers).properties(height=height))


def trend_lines(tr: pd.DataFrame, metric: str = "spearman", height: int = 300) -> alt.TopLevelMixin:
    data = tr.assign(name=tr["predictor"].map(PREDICTORS))
    order = list(PREDICTORS.values())
    color = alt.Color("name:N", title=None, sort=order,
                      scale=alt.Scale(domain=order, range=[GREEN, FPL_GREY, LAST5_GREY]))
    dash = alt.StrokeDash("name:N", sort=order, legend=None,
                          scale=alt.Scale(domain=order, range=[[1, 0], [1, 0], [5, 4]]))
    size = alt.Size("name:N", legend=None, scale=alt.Scale(domain=order, range=[3, 2, 2]))
    base = alt.Chart(data).encode(
        x=alt.X("gw:O", title="Gameweek", axis=alt.Axis(labelAngle=0)),
        y=alt.Y(f"{metric}:Q", title=METRICS[metric][0], scale=alt.Scale(zero=False),
                axis=alt.Axis(tickCount=5)),
        color=color)
    lines = base.mark_line().encode(strokeDash=dash, size=size)
    points = base.mark_point(filled=True, size=70, stroke=SURFACE, strokeWidth=2).encode(
        tooltip=[alt.Tooltip("gw:O", title="Gameweek"), alt.Tooltip("name:N", title="Predictor"),
                 alt.Tooltip(f"{metric}:Q", title=METRICS[metric][0], format=".3f"),
                 alt.Tooltip("n:Q", title="Players", format=",")])
    last = data[data["gw"] == data["gw"].max()]
    labels = alt.Chart(last).mark_text(align="left", dx=10, fontSize=12, fontWeight=600, color=INK).encode(
        x="gw:O", y=f"{metric}:Q", text="name:N")
    return style(alt.layer(lines, points, labels).properties(height=height, padding={"right": 110}))


def component_rows(rows: pd.DataFrame) -> pd.DataFrame:
    parts = rows.melt(id_vars="gw", value_vars=list(PART_COLUMNS), var_name="col", value_name="points")
    parts["part"] = parts["col"].map(PART_COLUMNS)
    parts = parts.groupby(["gw", "part"], as_index=False)["points"].sum()
    parts = parts[parts["points"].abs() > 0.005]
    parts["order"] = parts["part"].map({p: k for k, p in enumerate(PARTS)})
    return parts


def component_bars(rows: pd.DataFrame, height: int = 300) -> alt.TopLevelMixin:
    parts = component_rows(rows)
    shown = [p for p in PARTS if p in set(parts["part"])]
    bars = alt.Chart(parts).mark_bar(size=28, stroke=SURFACE, strokeWidth=2, cornerRadius=3).encode(
        x=alt.X("gw:O", title="Gameweek", axis=alt.Axis(labelAngle=0)),
        y=alt.Y("sum(points):Q", title="Expected points", axis=alt.Axis(tickCount=5)),
        color=alt.Color("part:N", title=None, sort=shown,
                        scale=alt.Scale(domain=shown, range=[PARTS[p] for p in shown])),
        order=alt.Order("order:Q"),
        tooltip=[alt.Tooltip("gw:O", title="Gameweek"), alt.Tooltip("part:N", title="Part"),
                 alt.Tooltip("points:Q", title="Expected points", format=".2f")])
    totals = alt.Chart(rows[["gw", "xp"]]).mark_text(dy=-9, fontWeight=700, fontSize=13, color=INK).encode(
        x="gw:O", y="xp:Q", text=alt.Text("xp:Q", format=".1f"))
    return style(alt.layer(bars, totals).properties(height=height))


def budget_curve(curve: pd.DataFrame, budget: float, height: int = 240) -> alt.TopLevelMixin:
    base = alt.Chart(curve).encode(
        x=alt.X("Budget (£m):Q", scale=alt.Scale(zero=False), axis=alt.Axis(labelExpr="'£' + format(datum.value, '.1f') + 'm'", tickCount=7)),
        y=alt.Y("Objective:Q", title="Best squad's xP", scale=alt.Scale(zero=False), axis=alt.Axis(tickCount=5)))
    line = base.mark_line(color=GREEN, strokeWidth=2.5)
    points = base.mark_point(filled=True, size=70, color=GREEN, stroke=SURFACE, strokeWidth=2).encode(
        tooltip=[alt.Tooltip("Budget (£m):Q", format=".1f"), alt.Tooltip("Objective:Q", format=".1f")])
    now = curve[curve["Budget (£m)"] == budget]
    mark = alt.Chart(now).mark_point(size=180, color=INK, strokeWidth=2).encode(
        x="Budget (£m):Q", y="Objective:Q")
    label = alt.Chart(now).mark_text(dy=-16, color=INK, fontWeight=600, fontSize=12).encode(
        x="Budget (£m):Q", y="Objective:Q", text=alt.value("your budget"))
    return style(alt.layer(line, points, mark, label).properties(height=height))


def season_bars(weeks: pd.DataFrame, height: int = 260) -> alt.TopLevelMixin:
    """The model team's points per gameweek (green bars) against the FPL average (grey tick),
    and what the model expected (open circle): the gap between circle and bar is the
    optimizer's curse made visible."""
    done = weeks[weeks["finished"]].copy()
    done["gw"] = done["gw"].astype(int)
    x = alt.X("gw:O", title="Gameweek", axis=alt.Axis(labelAngle=0))
    tooltip = [alt.Tooltip("gw:O", title="Gameweek"), alt.Tooltip("points:Q", title="Model team"),
               alt.Tooltip("fpl_average:Q", title="FPL average"), alt.Tooltip("expected:Q", title="Expected", format=".1f"),
               alt.Tooltip("fpl_highest:Q", title="Best manager")]
    bars = alt.Chart(done).mark_bar(size=26, cornerRadiusEnd=4, color=GREEN).encode(
        x=x, y=alt.Y("points:Q", title="Points", axis=alt.Axis(tickCount=5)), tooltip=tooltip)
    labels = alt.Chart(done).mark_text(dy=-8, color=INK, fontWeight=700, fontSize=12).encode(
        x=x, y="points:Q", text="points:Q")
    avg = alt.Chart(done).mark_tick(color=FPL_GREY, thickness=3, size=34).encode(x=x, y="fpl_average:Q",
                                                                                  tooltip=tooltip)
    expected = alt.Chart(done).mark_point(color=INK, size=60, strokeWidth=2, filled=False).encode(
        x=x, y="expected:Q", tooltip=tooltip)
    return style(alt.layer(bars, avg, expected, labels).properties(height=height))
