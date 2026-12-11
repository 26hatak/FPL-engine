"""FPL Engine website. Run from the project root:

    streamlit run app/streamlit_app.py

Eight pages, each a file in app/views/. The theme is in .streamlit/config.toml;
the few styles Streamlit's theme can't set are below.
"""
from pathlib import Path

import streamlit as st

BRAND = Path(__file__).resolve().parent.parent / "assets" / "brand"   # drawn by src/make_logo.py
st.set_page_config(page_title="FPL Engine", page_icon=str(BRAND / "icon.png"), layout="wide")
st.logo(str(BRAND / "logo_header.png"), size="large")

st.html("""<style>
.block-container{max-width:1240px;padding-top:4.2rem}
[data-testid="stMetricValue"],h1,h2,h3{font-variant-numeric:tabular-nums}
h1{font-size:3.2rem!important;line-height:1!important}
.fe-hero{margin:-.4rem 0 1.6rem;max-width:62ch}
.fe-hero h1{font-family:"Barlow Condensed",sans-serif;font-weight:700;font-size:3.4rem;line-height:.95;
  margin:0 0 .5rem;color:#14213D;padding:0}
.fe-hero p{font-size:1.15rem;line-height:1.45;color:#4A5873;margin:0}
hr{margin:2rem 0 1.2rem!important}
[data-testid="stMarkdownContainer"] > p,[data-testid="stMarkdownContainer"] li{max-width:78ch}
</style>""")

pages = [
    st.Page("views/home.py", title="Home", icon=":material/stadium:", default=True),
    st.Page("views/track_record.py", title="Track record", icon=":material/insights:"),
    st.Page("views/model_team.py", title="Watch it play", icon=":material/smart_toy:", url_path="watch"),
    st.Page("views/players.py", title="Players", icon=":material/person_search:"),
    st.Page("views/picks.py", title="Picks", icon=":material/recommend:"),
    st.Page("views/wildcard.py", title="Wildcard", icon=":material/grid_view:"),
    st.Page("views/my_team.py", title="My transfers", icon=":material/swap_horiz:"),
    st.Page("views/the_math.py", title="The math", icon=":material/function:", url_path="math"),
]
page = st.navigation(pages, position="top")
try:                                    # anonymous visit counts (src/usage.py); never blocks the page
    from common import track
    track(page.url_path or "home", title=page.title)
except Exception:
    pass
page.run()
