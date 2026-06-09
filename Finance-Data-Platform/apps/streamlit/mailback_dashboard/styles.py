"""CSS for the mailback Streamlit dashboard."""

from __future__ import annotations

import streamlit as st

APP_HEADER_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
.app-header-title h1 {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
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
.app-header-block {
    margin-bottom: 0.5rem;
}
.app-header-accent {
    height: 3px;
    margin-top: 0.4rem;
    border-radius: 999px;
    background: linear-gradient(90deg, #3b82f6, #8b5cf6, #22c55e);
}
div[data-testid="column"]:has(button[kind="primary"]) {
    display: flex;
    flex-direction: column;
    align-items: stretch;
    justify-content: flex-start;
    padding-top: 0.15rem;
    gap: 0.5rem;
}
.sync-step-indicator {
    margin-bottom: 0.75rem;
}
.sync-step-heading {
    font-size: 0.78rem;
    font-weight: 600;
    color: #64748b;
    margin: 0.35rem 0 0.25rem 0;
    text-transform: uppercase;
    letter-spacing: 0.04em;
}
.sync-step-row {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem 1rem;
    align-items: center;
    margin-bottom: 0.25rem;
}
.sync-step {
    font-size: 0.85rem;
    font-weight: 500;
}
.sync-step-done { color: #16a34a; }
.sync-step-active { color: #2563eb; font-weight: 600; }
.sync-step-pending { color: #94a3b8; }
.sync-step-detail {
    font-size: 0.8rem;
    color: #64748b;
}
div[data-testid="stProgressBar"] > div {
    background-color: #dcfce7 !important;
}
div[data-testid="stProgressBar"] > div > div {
    background-color: #16a34a !important;
}
</style>
"""

MAIN_CSS = """
<style>
/* ─── Google Font import ─── */
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

/* ─── Global ─── */
section.main {
    background: #f8fafc;
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
}
section.main .block-container {
    padding-top: 0.75rem;
    padding-bottom: 1.25rem;
    max-width: 1180px;
}
section.main div[data-testid="stVerticalBlock"] > div {
    gap: 0.25rem;
}
button[data-baseweb="tab"] {
    font-size: 0.95rem !important;
    font-weight: 600 !important;
}
div[data-testid="stVerticalBlockBorderWrapper"] {
    padding: 0.7rem 0.8rem !important;
    margin-bottom: 0.55rem !important;
}
div[data-testid="stMetric"] {
    padding: 0.15rem 0;
}
div[data-testid="stMetricLabel"] p {
    font-size: 0.78rem;
}
div[data-testid="stSelectbox"] {
    margin-bottom: 0.25rem;
}

/* ─── Dashboard section typography ─── */
.dashboard-section-title {
    font-family: 'Inter', sans-serif;
    font-size: 1.3rem;
    font-weight: 700;
    color: #0f172a;
    margin: 0 0 0.2rem 0;
    letter-spacing: -0.02em;
}
.dashboard-section-caption {
    font-size: 0.92rem;
    color: #64748b;
    margin: 0 0 0.4rem 0;
    font-weight: 500;
    line-height: 1.4;
}
.chart-column-spacer {
    min-height: 0;
}

/* ─── Topbar ─── */
.run-log-topbar {
    padding-bottom: 1rem;
    margin-bottom: 0.5rem;
    border-bottom: 3px solid transparent;
    border-image: linear-gradient(90deg, #3b82f6, #8b5cf6, #3b82f6) 1;
}
.run-log-topbar h2 {
    font-family: 'Inter', sans-serif;
    font-size: 1.6rem;
    font-weight: 800;
    color: #0f172a;
    margin: 0 0 0.4rem 0;
    letter-spacing: -0.02em;
}
.run-log-topbar p {
    color: #64748b;
    font-size: 0.88rem;
    margin: 0;
    line-height: 1.5;
}

/* ─── Report header labels ─── */
.run-log-report-label {
    font-size: 0.72rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: #94a3b8;
    margin: 0 0 0.3rem 0;
}
.run-log-report-value {
    font-size: 0.95rem;
    font-weight: 700;
    color: #0f172a;
    margin: 0 0 0.65rem 0;
}

/* ─── KPI Cards ─── */
.run-log-kpi-row {
    margin-bottom: 0.75rem;
}
.run-log-kpi-card {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-left: 4px solid #3b82f6;
    border-radius: 14px;
    padding: 0.85rem 1rem 0.75rem;
    min-height: 96px;
    box-shadow: 0 1px 3px rgba(15, 23, 42, 0.05);
    transition: transform 0.2s ease, box-shadow 0.2s ease;
    position: relative;
    overflow: hidden;
}
.run-log-kpi-card:hover {
    transform: translateY(-2px);
    box-shadow: 0 6px 16px rgba(15, 23, 42, 0.08), 0 2px 4px rgba(15, 23, 42, 0.04);
}
.run-log-kpi-card::after {
    content: '';
    position: absolute;
    top: 0; right: 0;
    width: 60px; height: 60px;
    background: linear-gradient(135deg, rgba(59,130,246,0.04) 0%, transparent 60%);
    border-radius: 0 14px 0 0;
    pointer-events: none;
}
.run-log-kpi-card .kpi-icon {
    font-size: 1.15rem;
    margin-bottom: 0.25rem;
    display: block;
    line-height: 1;
}
.run-log-kpi-card .kpi-title {
    font-size: 0.75rem;
    font-weight: 600;
    color: #64748b;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    margin: 0 0 0.4rem 0;
}
.run-log-kpi-card .kpi-value {
    font-size: 1.85rem;
    font-weight: 800;
    color: #0f172a;
    margin: 0 0 0.3rem 0;
    line-height: 1.1;
    letter-spacing: -0.02em;
}
.run-log-kpi-card .kpi-sub {
    font-size: 0.72rem;
    color: #94a3b8;
    margin: 0;
    font-weight: 500;
}
/* KPI accent colors */
.kpi-accent-blue   { border-left-color: #3b82f6; }
.kpi-accent-green  { border-left-color: #22c55e; }
.kpi-accent-amber  { border-left-color: #f59e0b; }
.kpi-accent-slate  { border-left-color: #64748b; }
.kpi-accent-red    { border-left-color: #ef4444; }

/* ─── Panels ─── */
.run-log-panel {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 16px;
    padding: 1rem 1.15rem 1.15rem;
    box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
    min-height: 0;
    transition: box-shadow 0.25s ease;
}
.run-log-panel:hover {
    box-shadow: 0 4px 14px rgba(15, 23, 42, 0.07);
}
.run-log-panel-header {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    margin-bottom: 0.65rem;
    gap: 0.5rem;
}
.run-log-panel-header h3 {
    font-family: 'Inter', sans-serif;
    font-size: 1.15rem;
    font-weight: 700;
    color: #0f172a;
    margin: 0;
}
.run-log-panel-sub {
    font-size: 0.78rem;
    color: #94a3b8;
    margin: -0.25rem 0 0.65rem 0;
    font-weight: 500;
}

/* ─── Processing Funnel ─── */
.run-log-funnel {
    display: flex;
    align-items: stretch;
    gap: 0.5rem;
    flex-wrap: wrap;
}
.run-log-funnel-step {
    flex: 1 1 120px;
    border-radius: 14px;
    padding: 0.75rem 0.85rem;
    text-align: center;
    color: #fff;
    min-width: 100px;
    transition: transform 0.2s ease, box-shadow 0.2s ease;
    position: relative;
    overflow: hidden;
}
.run-log-funnel-step:hover {
    transform: scale(1.03);
    box-shadow: 0 4px 12px rgba(0,0,0,0.15);
}
.run-log-funnel-step::before {
    content: '';
    position: absolute;
    top: 0; left: 0; right: 0; bottom: 0;
    background: linear-gradient(180deg, rgba(255,255,255,0.12) 0%, transparent 50%);
    pointer-events: none;
    border-radius: 14px;
}
.run-log-funnel-step .step-label {
    font-size: 0.72rem;
    font-weight: 600;
    opacity: 0.95;
    margin-bottom: 0.4rem;
    line-height: 1.25;
    text-transform: uppercase;
    letter-spacing: 0.03em;
}
.run-log-funnel-step .step-value {
    font-size: 1.7rem;
    font-weight: 800;
    margin: 0;
    letter-spacing: -0.02em;
}
.run-log-funnel-arrow {
    display: flex;
    align-items: center;
    color: #cbd5e1;
    font-size: 1.3rem;
    padding: 0 0.15rem;
    flex: 0 0 auto;
    transition: color 0.2s;
}
.run-log-funnel:hover .run-log-funnel-arrow {
    color: #94a3b8;
}
.funnel-blue   { background: linear-gradient(135deg, #3b82f6, #2563eb); }
.funnel-purple { background: linear-gradient(135deg, #8b5cf6, #7c3aed); }
.funnel-slate  { background: linear-gradient(135deg, #475569, #334155); }
.funnel-green  { background: linear-gradient(135deg, #22c55e, #16a34a); }

/* ─── Skip / classification bars ─── */
.run-log-panels-row {
    margin-bottom: 0.75rem;
}
.run-log-skip-row {
    display: grid;
    grid-template-columns: 135px 1fr 45px;
    align-items: center;
    gap: 0.75rem;
    margin-bottom: 0.55rem;
    padding: 0.2rem 0;
    transition: background 0.15s;
    border-radius: 6px;
}
.run-log-skip-row:hover {
    background: #f8fafc;
}
.run-log-skip-row:last-child { margin-bottom: 0; }
.run-log-skip-label {
    font-size: 0.82rem;
    font-weight: 600;
    color: #334155;
}
.run-log-skip-bar-wrap {
    background: #f1f5f9;
    border-radius: 999px;
    height: 14px;
    overflow: hidden;
}
.run-log-skip-bar {
    height: 100%;
    border-radius: 999px;
    min-width: 2px;
    transition: width 0.6s cubic-bezier(0.4, 0, 0.2, 1);
}
.run-log-skip-count {
    font-size: 0.9rem;
    font-weight: 700;
    color: #0f172a;
    text-align: right;
    font-variant-numeric: tabular-nums;
}
.bar-orange { background: linear-gradient(90deg, #f97316, #fb923c); }
.bar-gray   { background: linear-gradient(90deg, #94a3b8, #b0bec5); }
.bar-purple { background: linear-gradient(90deg, #8b5cf6, #a78bfa); }
.bar-red    { background: linear-gradient(90deg, #ef4444, #f87171); }

/* ─── Classification rows ─── */
.run-log-classify-row-wrap {
    margin-bottom: 0.75rem;
}
.run-log-classify-row {
    display: grid;
    grid-template-columns: 155px 1fr 50px;
    gap: 12px;
    align-items: center;
    margin: 6px 0;
    font-size: 13px;
    color: #374151;
    padding: 0.2rem 0;
    transition: background 0.15s;
    border-radius: 6px;
}
.run-log-classify-row:hover {
    background: #f8fafc;
}
.run-log-classify-bar-wrap {
    background: #f1f5f9;
    border-radius: 999px;
    height: 14px;
    overflow: hidden;
}
.run-log-classify-bar {
    height: 100%;
    border-radius: 999px;
    min-width: 2px;
    background: #3b82f6;
    transition: width 0.6s cubic-bezier(0.4, 0, 0.2, 1);
}
.run-log-classify-val {
    font-size: 13px;
    color: #475569;
    font-weight: 600;
    text-align: right;
    font-variant-numeric: tabular-nums;
}

/* ─── Section headers ─── */
.run-log-section-header {
    margin-bottom: 0.55rem;
    padding-left: 0.85rem;
    border-left: 3px solid #3b82f6;
}
.run-log-section-title {
    font-family: 'Inter', sans-serif;
    font-size: 1.3rem;
    font-weight: 700;
    color: #0f172a;
    margin: 0 0 0.2rem 0;
}
.run-log-section-header .section-caption {
    font-size: 0.82rem;
    color: #94a3b8;
    margin: 0;
    font-weight: 500;
}

/* ─── Badges ─── */
.badge {
    display: inline-block;
    padding: 5px 12px;
    border-radius: 999px;
    font-size: 11.5px;
    font-weight: 600;
    letter-spacing: 0.02em;
    white-space: nowrap;
    transition: transform 0.15s;
}
.badge:hover {
    transform: scale(1.05);
}
.b-green  { background: #dcfce7; color: #166534; box-shadow: 0 1px 4px rgba(22,101,52,0.1); }
.b-amber  { background: #fef3c7; color: #92400e; box-shadow: 0 1px 4px rgba(146,64,14,0.1); }
.b-slate  { background: #e2e8f0; color: #334155; box-shadow: 0 1px 4px rgba(51,65,85,0.08); }
.b-red    { background: #fee2e2; color: #991b1b; box-shadow: 0 1px 4px rgba(153,27,27,0.1); }

/* ─── Run history ─── */
.run-history-table-wrap {
    /* wrapper for the run history block */
}
.run-history-hdr {
    font-size: 0.72rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: #94a3b8;
    padding-bottom: 0.45rem;
    margin-bottom: 0.25rem;
    border-bottom: 2px solid #e2e8f0;
}
.run-history-active-row {
    background: #eff6ff;
    border-radius: 10px;
    padding: 0.6rem 0.85rem;
    margin-bottom: 0.35rem;
    border: 1.5px solid #93c5fd;
    box-shadow: 0 0 0 3px rgba(59, 130, 246, 0.08);
    transition: box-shadow 0.2s;
}
.run-history-row {
    padding: 0.6rem 0.85rem;
    margin-bottom: 0.35rem;
    border-bottom: 1px solid #f1f5f9;
    border-radius: 8px;
    transition: background 0.15s, box-shadow 0.15s;
}
.run-history-row:hover {
    background: #f8fafc;
    box-shadow: 0 1px 3px rgba(15,23,42,0.04);
}
.run-history-row:last-child {
    border-bottom: none;
}

/* ─── Scrollbar ─── */
.run-history-table-wrap::-webkit-scrollbar {
    width: 6px;
    height: 6px;
}
.run-history-table-wrap::-webkit-scrollbar-track {
    background: #f1f5f9;
    border-radius: 999px;
}
.run-history-table-wrap::-webkit-scrollbar-thumb {
    background: #cbd5e1;
    border-radius: 999px;
}
.run-history-table-wrap::-webkit-scrollbar-thumb:hover {
    background: #94a3b8;
}

/* ─── Local reports shared styles ─── */
.local-section-header {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    margin-bottom: 0.25rem;
}
.local-section-header h3 {
    font-family: 'Inter', sans-serif;
    font-size: 1.15rem;
    font-weight: 700;
    color: #0f172a;
    margin: 0;
}
.local-section-header .section-icon {
    font-size: 1.15rem;
}
.local-section-caption {
    font-size: 0.82rem;
    color: #94a3b8;
    margin: 0 0 1rem 0;
    font-weight: 500;
}
.local-metric-card {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 14px;
    padding: 1rem 1.1rem 0.9rem;
    box-shadow: 0 1px 3px rgba(15, 23, 42, 0.05);
    transition: transform 0.2s ease, box-shadow 0.2s ease;
}
.local-metric-card:hover {
    transform: translateY(-2px);
    box-shadow: 0 6px 16px rgba(15, 23, 42, 0.08);
}
.local-metric-card--flat {
    background: #f8fafc;
    border: none;
    box-shadow: none;
    padding: 0.6rem 0.75rem 0.55rem;
}
.local-metric-card--flat:hover {
    transform: none;
    box-shadow: none;
}
.local-metric-card-icon {
    font-size: 1.5rem;
    margin-bottom: 0.25rem;
    line-height: 1;
}
.local-metric-card-label {
    font-size: 0.88rem;
    font-weight: 600;
    color: #64748b;
    text-transform: uppercase;
    margin: 0 0 0.25rem 0;
    letter-spacing: 0.02em;
}
.local-metric-card-value {
    font-size: 1.75rem;
    font-weight: 800;
    color: #0f172a;
    margin: 0;
    line-height: 1;
}
.spacer-sm { margin-top: 0.2rem; }
.spacer-md { margin-top: 0.4rem; }
.spacer-lg { margin-top: 0.6rem; }
</style>
"""

HIDE_SIDEBAR_CSS = """
<style>
section[data-testid="stSidebar"] {
    display: none !important;
}
section[data-testid="stMain"] > div {
    max-width: 100%;
}
</style>
"""


def inject_app_header_css() -> None:
    st.markdown(APP_HEADER_CSS, unsafe_allow_html=True)


EMAIL_REVIEW_MODAL_CSS = """
<style>
div[data-testid="stModal"] [role="dialog"],
div[data-testid="stDialog"] [role="dialog"] {
    max-width: min(96vw, 1680px) !important;
    width: min(96vw, 1680px) !important;
}
div[data-testid="stModal"] [role="dialog"] > div,
div[data-testid="stDialog"] [role="dialog"] > div {
    max-width: 100%;
}
</style>
"""


def inject_main_css() -> None:
    st.markdown(MAIN_CSS, unsafe_allow_html=True)


def inject_email_review_modal_css() -> None:
    st.markdown(EMAIL_REVIEW_MODAL_CSS, unsafe_allow_html=True)
