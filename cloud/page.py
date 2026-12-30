"""Shows Cognify in the whole window."""

import streamlit as st

st.set_page_config(page_title="Cognify", page_icon="📄", layout="wide")
st.markdown(
    """
    <style>
      header[data-testid="stHeader"], footer { display: none; }
      .stApp { overflow: hidden; }
      .cognify { position: fixed; inset: 0; width: 100vw; height: 100dvh; border: 0; z-index: 10; background: #cfdad4; }
    </style>
    <iframe class="cognify" src="cognify/" title="Cognify" allow="clipboard-write"></iframe>
    """,
    unsafe_allow_html=True,
)
