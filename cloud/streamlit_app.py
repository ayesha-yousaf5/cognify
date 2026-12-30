"""Puts Cognify online with Streamlit Community Cloud (main file: cloud/streamlit_app.py).

Streamlit only opens the door: Cognify itself runs under /cognify/ in public mode.
Optional secrets: GROQ_API_KEY for a few free questions, FREE_REQUESTS_PER_DAY, FREE_REQUESTS_PER_VISITOR.
"""

import os
import sys
from pathlib import Path

import streamlit as st
from starlette.routing import Mount

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ["PUBLIC"] = "1"          # before the backend is loaded
try:
    for name in ("GROQ_API_KEY", "GROQ_MODEL", "FREE_REQUESTS_PER_DAY", "FREE_REQUESTS_PER_VISITOR"):
        if name in st.secrets:
            os.environ[name] = str(st.secrets[name])
except FileNotFoundError:           # no secrets were set
    pass

from backend.main import app as cognify  # noqa: E402

app = st.App(Path(__file__).with_name("page.py"), routes=[Mount("/cognify", app=cognify)])
