"""FPL Engine website. Run from the project root:

    streamlit run app/streamlit_app.py

Five pages; each is a file in app/views/.
"""
import streamlit as st

st.set_page_config(page_title="FPL Engine", page_icon="⚽", layout="wide")

pages = [
    st.Page("views/home.py", title="How it works", icon="🏠", default=True),
    st.Page("views/track_record.py", title="Track record vs FPL", icon="📈"),
    st.Page("views/players.py", title="Player xP", icon="🔎"),
    st.Page("views/wildcard.py", title="Wildcard optimizer", icon="🧮"),
    st.Page("views/my_team.py", title="Plan my transfers", icon="🔁"),
]
st.navigation(pages).run()
