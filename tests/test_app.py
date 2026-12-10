"""The website: every page renders without an exception, on the real tables.

Streamlit's AppTest runs a page's script headless, the way a browser visit
would, so a broken page fails the daily job instead of a visitor. Skipped
where the processed tables don't exist. The planner page is only loaded
empty: planning needs the FPL API, which tests don't call.
"""
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

PROCESSED = Path("data/processed")
pytestmark = pytest.mark.skipif(not (PROCESSED / "track_record.parquet").exists(),
                                reason="run python src/build_all.py first")
APP = str(Path(__file__).resolve().parent.parent / "app" / "streamlit_app.py")


@pytest.mark.parametrize("page", ["views/home.py", "views/track_record.py", "views/players.py", "views/picks.py",
                                  "views/wildcard.py", "views/my_team.py", "views/the_math.py",
                                  "views/model_team.py"])
def test_page_renders(page):
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.switch_page(page).run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.title, f"{page} rendered no title"


def test_track_record_has_every_predictor_each_week():
    import pandas as pd
    tr = pd.read_parquet(PROCESSED / "track_record.parquet")
    assert tr["gw"].min() >= 6                                   # first GW with a pre-deadline snapshot
    assert (tr.groupby("gw")["predictor"].nunique() == 3).all()
    assert tr[["spearman", "mae"]].notna().all().all()


def test_player_card_escapes_text_and_falls_back_to_shirt():
    """Names and news come from the FPL API: they must never be injected as raw HTML."""
    import sys
    import pandas as pd
    sys.path.insert(0, str(Path(APP).parent))
    from pitch import card
    info = pd.DataFrame({"web_name": ["<b>X</b>"], "team_code": [43], "position": ["GK"], "club": ["MCI"],
                         "price": [5.0], "chance_of_playing_next_round": [25.0], "news": ['"hurt"']},
                        index=[1])
    html = card(1, info, sub="4.0 xP|<i>BRE</i> (H)", captain=True)
    assert "<b>X</b>" not in html and "&lt;b&gt;X&lt;/b&gt;" in html
    assert "<i>" not in html and "&quot;hurt&quot;" in html
    assert "shirt_43_1-110.webp" in html            # GK shirt as the photo fallback
    assert "fpl-flag out" in html and 'fpl-c">C' in html


def test_math_page_formulas_match_the_model():
    """The math page recomputes appearance, goals, assists, clean sheet and DefCon from the
    published drivers. Those hand formulas must equal the stored components for every
    single-fixture player, or the page would show a wrong worked example."""
    import pandas as pd
    import yaml
    root = Path(APP).parent.parent
    xp = pd.read_parquet(root / "data" / "processed" / "xp_components.parquet")
    sc = yaml.safe_load(open(root / "scoring.yaml"))
    r = xp[xp["n_fixtures"] == 1]
    m90 = r["exp_mins"] / 90
    checks = {
        "xp_appear": (r["p_play"] - r["p60"]) + 2 * r["p60"],
        "xp_goals": r["position"].map(sc["goal"]) * r["lambda_g"] * m90,
        "xp_assists": sc["assist"] * r["lambda_a"] * m90,
        "xp_cs": r["position"].map(sc["clean_sheet"]) * r["p60"] * r["p_cs"],
        "xp_defcon": sc["defensive_contribution"]["points"] * r["p60"] * r["p_defcon"],
    }
    for col, mine in checks.items():
        assert (mine - r[col]).abs().max() < 1e-6, col
