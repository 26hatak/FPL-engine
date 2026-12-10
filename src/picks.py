"""Who to look at this week: four groups of players for the website's Picks page.

    popular        the most-owned players
    underrated     owned by few, high predicted points (xP) for the price
    overrated      owned by many, while someone similar-priced is predicted well above
    take_the_risk  owned by few, the most points *if he plays*: doubtful,
                   rotation risk, an easy run of fixtures, or simply ignored

Each group is a plain filter and sort on one table (picks_table). Every
cut-off is a named constant below, so the page can state it in plain words
and a test can check it by hand. No Streamlit here: app/views/picks.py only
lays the groups out.

Leakage: none for the page itself, which recommends from today's data only
(latest prices, ownership and FPL news; xP for the coming 6 gameweeks). If
these groups are ever backtested, ownership, status and news must come from
the snapshot before each deadline (players_daily), never from `prices`,
which is always the latest day.
"""
from __future__ import annotations

import pandas as pd

from content_posts import HORIZON, better_alternatives, player_table

GROUP_N = 10                   # players listed in each group

UNDERRATED_MAX_OWNED = 5.0     # owned by fewer than 5% of managers
UNDERRATED_TOP_SHARE = 0.25    # predicted in the top 25% of his position over 6 GWs

# Same rule as the "avoid" social post (content_posts.avoid_popular), on purpose:
# the website and the posts never disagree about who is overrated.
OVERRATED_MIN_OWNED = 15.0     # owned by at least 15%
OVERRATED_MIN_GAP = 2.0        # an alternative predicted 2+ points more over 6 GWs
OVERRATED_PRICE_SLACK = 0.5    # ... who costs at most £0.5m more

RISK_MAX_OWNED = 10.0          # owned by fewer than 10%
RISK_MIN_P_PLAY = 0.25         # at least a 25% chance he plays next GW
NAILED_P_PLAY = 0.80           # below 80%: flagged as a minutes risk
EASY_RUN_CLUBS = 5             # "easy fixtures": one of the 5 clubs with the lowest FPL difficulty


def fixture_runs(fixtures: pd.DataFrame, season: str, gw: int, horizon: int = HORIZON) -> pd.Series:
    """team_code -> average FPL fixture difficulty (1 easiest, 5 hardest) over
    GWs gw..gw+horizon-1. A double gameweek counts both matches, a blank none.

    FPL's own rating, not the model's: it's what managers mean by "a good run",
    and the model's view of fixtures is already inside xP."""
    f = fixtures[(fixtures["season"] == season) & fixtures["gw"].between(gw, gw + horizon - 1)]
    home = f[["team_h_code", "team_h_difficulty"]].set_axis(["team_code", "fdr"], axis=1)
    away = f[["team_a_code", "team_a_difficulty"]].set_axis(["team_code", "fdr"], axis=1)
    return pd.concat([home, away]).groupby("team_code")["fdr"].mean()


def picks_table(xpc: pd.DataFrame, players: pd.DataFrame, teams: pd.DataFrame, prices: pd.DataFrame,
                fixtures: pd.DataFrame) -> pd.DataFrame:
    """content_posts.player_table (name, club, position, price, owned, xp_gw, xp6,
    fixture, status, news) plus what the groups need:

    p_play        chance he plays in the next gameweek
    xp6_if_plays  predicted points over the next 6 GWs *given he plays*. Points
                  are 0 when a player doesn't play, so E[pts] = P(plays) * E[pts | plays],
                  i.e. E[pts | plays] = xp / p_play, summed over the weeks he might play.
    fdr6          his club's average FPL fixture difficulty over the next 6 GWs
    easy_run      his club has one of the EASY_RUN_CLUBS lowest fdr6 (ties included)
    """
    tbl = player_table(xpc, players, teams, prices)
    gw = tbl.attrs["gw"]
    window = xpc[xpc["gw"].between(gw, gw + HORIZON - 1)]
    first = window[window["gw"] == gw].set_index("player_code")
    tbl["p_play"] = first["p_play"].reindex(tbl.index).fillna(0.0)
    played = window[window["p_play"] > 0]
    if_plays = (played["xp"] / played["p_play"]).groupby(played["player_code"]).sum()
    tbl["xp6_if_plays"] = if_plays.reindex(tbl.index).fillna(0.0)

    runs = fixture_runs(fixtures, xpc["season"].iloc[0], gw)
    team = first["team_code"].reindex(tbl.index)
    tbl["fdr6"] = team.map(runs)
    easy = runs[runs.rank(method="min") <= EASY_RUN_CLUBS].index
    tbl["easy_run"] = team.isin(easy)
    return tbl


def popular(tbl: pd.DataFrame, n: int = GROUP_N) -> pd.DataFrame:
    """The n most-owned players, whatever their status: a popular player who is
    injured is exactly what managers need to see."""
    return tbl.sort_values("owned", ascending=False, kind="stable").head(n)


def underrated(tbl: pd.DataFrame, n: int = GROUP_N) -> pd.DataFrame:
    """Available players owned by fewer than UNDERRATED_MAX_OWNED %, predicted in
    the top UNDERRATED_TOP_SHARE of their position over 6 GWs, best xP per £m first.

    Two rules on purpose: xP per £m alone is topped by £4m benchwarmers with a
    few points; the top-quarter bar keeps only players who'd earn a place."""
    cut = tbl.groupby("position")["xp6"].transform(lambda s: s.quantile(1 - UNDERRATED_TOP_SHARE))
    fit = tbl[(tbl["owned"] < UNDERRATED_MAX_OWNED) & (tbl["status"] == "a") & (tbl["xp6"] >= cut)]
    fit = fit.assign(xp6_per_m=fit["xp6"] / fit["price"])
    return fit.sort_values("xp6_per_m", ascending=False, kind="stable").head(n)


def overrated(tbl: pd.DataFrame, n: int = GROUP_N) -> pd.DataFrame:
    """Players owned by at least OVERRATED_MIN_OWNED % whose best available
    alternative (same position, at most OVERRATED_PRICE_SLACK more) is predicted
    OVERRATED_MIN_GAP+ points more over 6 GWs. Biggest gap first; the
    alternative's columns are prefixed alt_."""
    better = better_alternatives(tbl, OVERRATED_MIN_OWNED, OVERRATED_MIN_GAP, OVERRATED_PRICE_SLACK).head(n)
    alt = tbl.loc[better["alt_code"], ["name", "club", "price", "xp6", "owned"]].add_prefix("alt_")
    alt.index = better.index
    return tbl.loc[better.index].join(better).join(alt)


def risk_reasons(p: pd.Series) -> str:
    """Why a take-the-risk player is a risk, in words: doubtful (with FPL's news),
    a minutes risk, an easy run, or just a differential."""
    why = []
    if p["status"] == "d":
        why.append(f"Doubtful: {p['news']}" if p["news"] else "Doubtful")
    elif p["p_play"] < NAILED_P_PLAY:
        why.append(f"May not play ({p['p_play']:.0%} chance)")
    if p["easy_run"]:
        why.append("Easy fixtures")
    return " · ".join(why) or f"Differential ({p['owned']:.1f}% owned)"


def take_the_risk(tbl: pd.DataFrame, n: int = GROUP_N, exclude=()) -> pd.DataFrame:
    """Players owned by fewer than RISK_MAX_OWNED %, available or doubtful, with
    at least a RISK_MIN_P_PLAY chance of playing next GW, ranked by predicted
    points if he plays (xp6_if_plays): the upside a manager buys by taking the
    minutes or the ownership risk. `exclude` drops players already listed
    elsewhere (the underrated group), so the groups don't repeat each other."""
    fit = tbl[(tbl["owned"] < RISK_MAX_OWNED) & tbl["status"].isin(["a", "d"])
              & (tbl["p_play"] >= RISK_MIN_P_PLAY) & ~tbl.index.isin(list(exclude))]
    fit = fit.sort_values("xp6_if_plays", ascending=False, kind="stable").head(n)
    return fit.assign(why=[risk_reasons(p) for _, p in fit.iterrows()])


def all_groups(tbl: pd.DataFrame, positions=None, n: int = GROUP_N) -> dict[str, pd.DataFrame]:
    """The four groups as the page shows them: the top n of each, at the given
    positions (all when None). Popular players that are also overrated get
    overrated=True; underrated players shown aren't repeated under take the risk.

    Every rule is applied to the whole table first and the position filter
    last, so "top 25% of his position" doesn't change when you filter."""
    def shown(group: pd.DataFrame) -> pd.DataFrame:
        return (group if positions is None else group[group["position"].isin(positions)]).head(n)

    everyone = len(tbl)
    over = overrated(tbl, n=everyone)
    under = shown(underrated(tbl, n=everyone))
    pop = popular(tbl, n=everyone).assign(overrated=lambda d: d.index.isin(over.index))
    return {"popular": shown(pop), "underrated": under, "overrated": shown(over),
            "risk": shown(take_the_risk(tbl, n=everyone, exclude=under.index))}
