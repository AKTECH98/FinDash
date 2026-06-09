"""CSS for the warehouse ingestion Streamlit dashboard."""

from __future__ import annotations

import streamlit as st

from apps.streamlit.shared.styles import APP_HEADER_CSS

WAREHOUSE_CSS = """
<style>
section.main {
    background: #f8fafc;
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
}
section.main .block-container {
    padding-top: 0.75rem;
    padding-bottom: 1.5rem;
    max-width: 1180px;
}
section.main div[data-testid="stVerticalBlock"] > div {
    gap: 0.35rem;
}
div[data-testid="stVerticalBlockBorderWrapper"] {
    padding: 0.85rem 1rem !important;
    margin-bottom: 0.75rem !important;
}
.app-header-block {
    margin-bottom: 0.65rem;
}
.app-header-title h1 {
    font-size: 2.1rem;
    font-weight: 800;
    color: #0f172a;
    margin: 0;
    letter-spacing: -0.03em;
}
.app-header-title p {
    font-size: 0.92rem;
    color: #64748b;
    margin: 0.3rem 0 0 0;
}
.kpi-row-spacer {
    height: 0.85rem;
}
.section-title {
    margin: 1.35rem 0 0.85rem 0;
}
.chart-panel {
    margin-bottom: 1.25rem;
    padding-bottom: 0.15rem;
}
.chart-section-spacer {
    height: 1rem;
}
button[data-baseweb="tab"] {
    font-size: 0.95rem !important;
    font-weight: 600 !important;
}
div[data-testid="stDialog"] [role="dialog"],
div[data-testid="stModal"] [role="dialog"] {
    max-width: 720px;
}
div[data-testid="stPlotlyChart"] {
    margin-bottom: 1.25rem;
}
</style>
"""


def inject_warehouse_css() -> None:
    st.markdown(APP_HEADER_CSS + WAREHOUSE_CSS, unsafe_allow_html=True)
