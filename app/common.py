"""Shared by every page: put src/ on the path, load tables once (cached), name lookups.

Layout only lives in app/. Every number shown comes from a tested function in
src/, so the website can't disagree with the command-line tools.
"""
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from app_data import load_table  # noqa: E402

PROCESSED = ROOT / "data" / "processed"
COMPONENTS = {"xp_appear": "Appearance", "xp_goals": "Goals", "xp_assists": "Assists",
              "xp_cs": "Clean sheet", "xp_saves": "Saves", "xp_conceded": "Goals conceded",
              "xp_defcon": "DefCon", "xp_bonus": "Bonus", "xp_cards": "Cards"}
POSITIONS = ["GK", "DEF", "MID", "FWD"]


@st.cache_data(ttl=3600, show_spinner="Loading the latest data…")
def table(name: str) -> pd.DataFrame:
    """Local data/processed/ on a laptop, the data-latest GitHub release when
    hosted (src/app_data.py). Re-read at most once an hour."""
    return load_table(name, PROCESSED)


@st.cache_data(ttl=3600, show_spinner=False)
def player_info() -> pd.DataFrame:
    """One row per current player: name, club, position, price (£m), news."""
    xp = table("xp_components")
    season = xp["season"].iloc[0]
    players = table("players")
    players = players[players["season"] == season].set_index("player_code")
    teams = table("teams")
    clubs = teams[teams["season"] == season].set_index("team_code")["team_short"]
    prices = table("prices").set_index("player_code")
    info = xp.drop_duplicates("player_code").set_index("player_code")[["team_code", "position"]]
    info = info.join(players["web_name"]).join(
        prices[["now_cost", "news", "selected_by_percent", "status", "chance_of_playing_next_round"]], how="inner")
    info["club"] = info["team_code"].map(clubs)
    info["selected_by_percent"] = pd.to_numeric(info["selected_by_percent"], errors="coerce")
    info["price"] = info["now_cost"] / 10
    return info.drop(columns="now_cost")


@st.cache_data(ttl=3600, show_spinner=False)
def fixture_labels(gw: int) -> dict:
    """player_code -> "IPS (A)" for gameweek gw ("BRE (H) + LIV (A)" in a double)."""
    xp = table("xp_components")
    clubs = club_names()
    week = xp[xp["gw"] == gw]
    return {p: " + ".join(f"{clubs.get(o, o)} ({'H' if h else 'A'})" for o, h in zip(opp, home)) or "no match"
            for p, opp, home in zip(week["player_code"], week["opponent"], week["home"])}


@st.cache_data(ttl=3600, show_spinner=False)
def player_outlook() -> dict:
    """player_code -> what the pitch's hover card shows: xP and opponent for each of
    the next 6 gameweeks, P(plays) next gameweek, and this week's 3 biggest components."""
    xp = table("xp_components").sort_values("gw")
    clubs = club_names()
    first = xp["gw"].min()
    out = {}
    for code, rows in xp.groupby("player_code"):
        weeks = [(int(r.gw), float(r.xp),
                  " + ".join(f"{clubs.get(o, o)} {'H' if h else 'A'}" for o, h in zip(r.opponent, r.home)) or "none")
                 for r in rows.itertuples()]
        now = rows[rows["gw"] == first]
        parts = now[list(COMPONENTS)].sum() if len(now) else pd.Series(dtype=float)
        top = [(COMPONENTS[c], float(v)) for c, v in parts.sort_values(ascending=False).items() if v > 0.05][:3]
        out[int(code)] = {"weeks": weeks, "p_play": float(now["p_play"].iloc[0]) if len(now) else 0.0,
                          "top": top}
    return out


@st.cache_data(ttl=3600, show_spinner=False)
def wildcard_inputs(source: str = "xp_components"):
    from wildcard import load_inputs
    return load_inputs(PROCESSED, source=source)


@st.cache_data(ttl=3600, show_spinner="Solving the wildcard…")
def wildcard_plan(budget: int = 1000, source: str = "xp_components"):
    """The best squad from scratch (src/wildcard.py), re-checked by check_plan."""
    from wildcard import check_plan, score_plan, solve_wildcard
    players, xp = wildcard_inputs(source)
    plan = solve_wildcard(players, xp, budget=budget)
    assert check_plan(plan, players, list(xp.columns), budget=budget) == []
    return plan, score_plan(plan, xp)


def club_names() -> dict:
    teams = table("teams")
    season = table("xp_components")["season"].iloc[0]
    return teams[teams["season"] == season].set_index("team_code")["team_short"].to_dict()


def as_of() -> str:
    t = table("xp_components")["as_of"].iloc[0]
    return pd.Timestamp(t).strftime("%d %b %Y, %H:%M UTC")


def footer() -> None:
    st.divider()
    st.caption(f"Data as of {as_of()}. Unofficial: not affiliated with the Premier League or FPL. "
               "Team import is read-only and never asks for a password. Visits are counted anonymously: no cookies, "
               "no IP addresses, no team IDs. Player photos, shirts and badges "
               "© the Premier League, loaded from its own servers. "
               "[Source code](https://github.com/26hatak/FPL-engine)")


def track(name: str, event: bool = False, title: str = "", key: str = "") -> None:
    """Count a page view or an event once per visit, anonymously (src/usage.py).
    `key` lets one event count again when what it's about changes (e.g. a new
    team), without that thing ever being sent."""
    import uuid

    import usage
    state = st.session_state
    visit = state.setdefault("_visit_id", uuid.uuid4().hex)
    if not usage.first_time(state.setdefault("_tracked", set()), f"{name}|{key}"):
        return
    try:
        agent = st.context.headers.get("User-Agent", "")
    except Exception:
        agent = ""
    usage.send_in_background(usage.config(st.secrets),
                             [usage.hit(name, visit, agent, event=event, title=title)])
