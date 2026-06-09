"""Unified Finance Data Platform — Streamlit entry point.

Launch with:
    streamlit run apps/streamlit/unified_dashboard/app.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

# Ensure project root is on sys.path
_ROOT = Path(__file__).resolve().parents[3]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from apps.streamlit.unified_dashboard.styles import inject_unified_css

# ── Page configuration (must be first Streamlit call) ──────────────────────
st.set_page_config(
    page_title="Finance Data Platform",
    page_icon="🏦",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Inject unified CSS ────────────────────────────────────────────────────
inject_unified_css()

# ── Define pages ──────────────────────────────────────────────────────────
command_center_page = st.Page(
    "pages/command_center.py",
    title="Command Center",
    icon="🏠",
    default=True,
)
mailback_page = st.Page(
    "pages/mailback.py",
    title="Mailback",
    icon="📊",
)
ingestion_page = st.Page(
    "pages/ingestion.py",
    title="Ingestion",
    icon="📥",
)

# ── Sidebar navigation ───────────────────────────────────────────────────
pg = st.navigation(
    [command_center_page, mailback_page, ingestion_page],
)

# ── Sidebar footer ───────────────────────────────────────────────────────
with st.sidebar:
    st.divider()
    st.caption("Finance Data Platform v1.0")

# ── Run the selected page ────────────────────────────────────────────────
pg.run()
