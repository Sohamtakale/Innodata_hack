"""VisionStress dashboard (PRD F11): a landing page, the interactive "Try it live" pipeline, and views of the committed
pipeline outputs. Models are called live only in Try it live ("Ask the models")."""

from __future__ import annotations

import streamlit as st
from dotenv import load_dotenv

import style

load_dotenv()  # local runs read API keys from .env; on Render they come from environment variables

st.set_page_config(page_title="VisionStress: stress-testing how AI reads charts", page_icon="◆", layout="wide")
style.inject()

pages = [
    st.Page("views/home.py", title="Home", icon=":material/home:", url_path="home", default=True),
    st.Page("views/try_it.py", title="Try it live", icon=":material/play_circle:", url_path="try-it"),
    st.Page("views/results.py", title="Results", icon=":material/insights:", url_path="results"),
    st.Page("views/failures.py", title="Failure explorer", icon=":material/bug_report:", url_path="failures"),
    st.Page("views/validation.py", title="Validation", icon=":material/verified:", url_path="validation"),
    st.Page("views/harbor.py", title="Harbor tasks", icon=":material/inventory_2:", url_path="harbor"),
]
st.navigation(pages, position="top").run()
