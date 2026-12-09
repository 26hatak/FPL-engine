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
    info = info.join(players["web_name"]).join(prices[["now_cost", "news", "selected_by_percent"]], how="inner")
    info["club"] = info["team_code"].map(clubs)
    info["price"] = info["now_cost"] / 10
    return info.drop(columns="now_cost")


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
               "Team import is read-only and never asks for a password. "
               "[Source on GitHub](https://github.com/26hatak/FPL-engine)")
