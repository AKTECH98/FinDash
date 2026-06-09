"""Shared Streamlit styles."""

from __future__ import annotations

import streamlit as st

APP_HEADER_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
html, body, [class*="css"] { font-family: Inter, sans-serif; }
.app-header-title {
    font-size: 1.75rem;
    font-weight: 700;
    color: #0f172a;
    margin: 0;
}
.app-header-subtitle {
    font-size: 0.95rem;
    color: #64748b;
    margin-top: 0.25rem;
}
.app-header-accent {
    height: 4px;
    width: 72px;
    border-radius: 999px;
    background: linear-gradient(90deg, #2563eb, #7c3aed, #059669);
    margin-top: 0.75rem;
}
.kpi-card {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 12px;
    padding: 0.85rem 0.95rem;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
    min-height: 4.25rem;
    height: 100%;
    box-sizing: border-box;
    overflow: hidden;
}
.kpi-label {
    font-size: 0.78rem;
    color: #64748b;
    margin-bottom: 0.35rem;
    line-height: 1.35;
    word-wrap: break-word;
    overflow-wrap: anywhere;
}
.kpi-value {
    font-size: 1.15rem;
    font-weight: 700;
    color: #0f172a;
    line-height: 1.35;
    word-wrap: break-word;
    overflow-wrap: anywhere;
}
.kpi-value-long {
    font-size: 0.88rem;
    font-weight: 600;
    color: #0f172a;
    line-height: 1.4;
    word-wrap: break-word;
    overflow-wrap: anywhere;
}
.kpi-row-spacer {
    height: 0.65rem;
}
.section-title {
    font-size: 1.05rem;
    font-weight: 600;
    color: #0f172a;
    margin: 1.25rem 0 0.75rem 0;
}
.page-header-row {
    display: flex;
    align-items: flex-end;
    justify-content: space-between;
    gap: 1rem;
    margin-bottom: 0.75rem;
}
.page-header-actions {
    flex-shrink: 0;
    padding-bottom: 0.35rem;
}
</style>
"""


def inject_app_header_css() -> None:
    st.markdown(APP_HEADER_CSS, unsafe_allow_html=True)


def render_app_header(title: str, subtitle: str) -> None:
    st.markdown(
        f"""
        <div class="app-header-title">{title}</div>
        <div class="app-header-subtitle">{subtitle}</div>
        <div class="app-header-accent"></div>
        """,
        unsafe_allow_html=True,
    )
