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


@pytest.mark.parametrize("page", ["views/home.py", "views/track_record.py", "views/players.py",
                                  "views/wildcard.py", "views/my_team.py"])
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
