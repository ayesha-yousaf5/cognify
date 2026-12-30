"""Shows Cognify in the whole window, above a thin strip where Streamlit puts its badge."""

import streamlit as st

st.set_page_config(page_title="Cognify", page_icon="📄", layout="wide")
st.markdown(
    """
    <style>
      header[data-testid="stHeader"], footer { display: none; }
      .stApp { overflow: hidden; }
      .cognify { position: fixed; inset: 0; width: 100vw; height: calc(100dvh - 48px); border: 0; z-index: 10; background: #cfdad4; }
      .strip { position: fixed; inset: auto 0 0 0; height: 48px; z-index: 10; display: flex; align-items: center; gap: 18px;
               padding: 0 130px 0 16px; background: #17332b; color: #fff; font-size: 15px; white-space: nowrap; overflow: hidden; }
      .strip a, .strip a:visited { color: #fff !important; text-decoration: underline; text-underline-offset: 3px; }
    </style>
    <iframe class="cognify" src="cognify/" title="Cognify" allow="clipboard-write"></iframe>
    <div class="strip"><span>Made by Ayesha Yousaf</span><a href="https://github.com/ayesha-yousaf5/cognify" target="_blank">See the code</a></div>
    """,
    unsafe_allow_html=True,
)
