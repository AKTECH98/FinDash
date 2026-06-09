"""CSS for the unified Finance Data Platform dashboard.

Merges shared, mailback and ingestion styles, resolves conflicts,
and adds unified-specific rules for the Command Center.
"""

from __future__ import annotations

import streamlit as st

# ── Base shared styles ──────────────────────────────────────────────────────
UNIFIED_CSS = """
<style>
/* ─── Google Font import ─── */
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

/* ─── Global ─── */
html, body, [class*="css"] {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
}
section.main {
    background: #f8fafc;
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
}
section.main .block-container {
    padding-top: 0.75rem;
    padding-bottom: 1.25rem;
    max-width: 1220px;
}

/* ─── Standardised vertical block gaps ─── */
section.main div[data-testid="stVerticalBlock"] > div {
    gap: 0.3rem;
}

/* ─── Standardised border-wrapper spacing ─── */
div[data-testid="stVerticalBlockBorderWrapper"] {
    padding: 0.8rem 0.95rem !important;
    margin-bottom: 0.65rem !important;
}

/* ─── Tab buttons ─── */
button[data-baseweb="tab"] {
    font-size: 0.95rem !important;
    font-weight: 600 !important;
}

/* ─── Metric cards ─── */
div[data-testid="stMetric"] {
    padding: 0.15rem 0;
}
div[data-testid="stMetricLabel"] p {
    font-size: 0.78rem;
}
div[data-testid="stSelectbox"] {
    margin-bottom: 0.25rem;
}

/* ─── App header ─── */
.app-header-block {
    margin-bottom: 0.6rem;
}
.app-header-title {
    font-size: 1.75rem;
    font-weight: 700;
    color: #0f172a;
    margin: 0;
}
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
.app-header-subtitle {
    font-size: 0.95rem;
    color: #64748b;
    margin-top: 0.25rem;
}
.app-header-accent {
    height: 3px;
    margin-top: 0.4rem;
    border-radius: 999px;
    background: linear-gradient(90deg, #3b82f6, #8b5cf6, #22c55e);
}

/* ─── Shared KPI cards ─── */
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

/* ─── Sidebar styling ─── */
section[data-testid="stSidebar"] {
    background: #0f172a;
    min-width: 230px;
}
section[data-testid="stSidebar"] [data-testid="stSidebarContent"] {
    padding-top: 1.5rem;
}
section[data-testid="stSidebar"] .stRadio label,
section[data-testid="stSidebar"] p,
section[data-testid="stSidebar"] span {
    color: #e2e8f0 !important;
}
section[data-testid="stSidebar"] hr {
    border-color: #1e293b;
}

/* ─── Unified Command Center ─── */
.unified-header {
    margin-bottom: 1rem;
}
.unified-header h1 {
    font-family: 'Inter', sans-serif;
    font-size: 2.2rem;
    font-weight: 800;
    color: #0f172a;
    margin: 0;
    letter-spacing: -0.03em;
}
.unified-header p {
    font-size: 0.95rem;
    color: #64748b;
    margin: 0.3rem 0 0 0;
}
.unified-accent {
    height: 4px;
    margin-top: 0.5rem;
    border-radius: 999px;
    background: linear-gradient(90deg, #2563eb, #7c3aed, #059669);
}

/* ─── Action button cards ─── */
.action-card {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 16px;
    padding: 1.1rem 1.2rem 1rem;
    box-shadow: 0 1px 3px rgba(15, 23, 42, 0.05);
    transition: transform 0.2s ease, box-shadow 0.2s ease;
    min-height: 130px;
    position: relative;
    overflow: hidden;
}
.action-card:hover {
    transform: translateY(-2px);
    box-shadow: 0 6px 18px rgba(15, 23, 42, 0.09), 0 2px 4px rgba(15, 23, 42, 0.04);
}
.action-card::after {
    content: '';
    position: absolute;
    top: 0; right: 0;
    width: 80px; height: 80px;
    border-radius: 0 16px 0 0;
    pointer-events: none;
}
.action-card-mailback::after {
    background: linear-gradient(135deg, rgba(59,130,246,0.06) 0%, transparent 60%);
}
.action-card-ingestion::after {
    background: linear-gradient(135deg, rgba(34,197,94,0.06) 0%, transparent 60%);
}
.action-card-both::after {
    background: linear-gradient(135deg, rgba(139,92,246,0.06) 0%, transparent 60%);
}
.action-card .action-icon {
    font-size: 1.5rem;
    margin-bottom: 0.3rem;
    display: block;
    line-height: 1;
}
.action-card .action-title {
    font-size: 0.92rem;
    font-weight: 700;
    color: #0f172a;
    margin: 0.15rem 0 0.25rem 0;
}
.action-card .action-desc {
    font-size: 0.78rem;
    color: #64748b;
    margin: 0;
    line-height: 1.4;
}

/* ─── Service section headers in command center ─── */
.service-section-header {
    display: flex;
    align-items: center;
    gap: 0.6rem;
    margin: 1rem 0 0.5rem 0;
    padding-left: 0.75rem;
    border-left: 3px solid;
}
.service-section-header.mailback-section {
    border-left-color: #3b82f6;
}
.service-section-header.ingestion-section {
    border-left-color: #22c55e;
}
.service-section-header h3 {
    font-family: 'Inter', sans-serif;
    font-size: 1.2rem;
    font-weight: 700;
    color: #0f172a;
    margin: 0;
}
.service-section-header .section-badge {
    display: inline-block;
    padding: 3px 10px;
    border-radius: 999px;
    font-size: 0.72rem;
    font-weight: 600;
    letter-spacing: 0.03em;
}
.service-section-header .section-badge.badge-mailback {
    background: #dbeafe;
    color: #1e40af;
}
.service-section-header .section-badge.badge-ingestion {
    background: #dcfce7;
    color: #166534;
}

/* ─── Status badge ─── */
.status-badge {
    display: inline-block;
    padding: 4px 12px;
    border-radius: 999px;
    font-size: 0.78rem;
    font-weight: 600;
    letter-spacing: 0.02em;
}
.status-success { background: #dcfce7; color: #166534; }
.status-failed  { background: #fee2e2; color: #991b1b; }
.status-running { background: #dbeafe; color: #1e40af; }
.status-idle    { background: #f1f5f9; color: #64748b; }

/* ─── Pipeline sequence indicator ─── */
.sequence-step {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    padding: 0.5rem 0;
}
.sequence-step .step-number {
    width: 28px;
    height: 28px;
    border-radius: 50%;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 0.78rem;
    font-weight: 700;
    flex-shrink: 0;
}
.step-active .step-number {
    background: #2563eb;
    color: #ffffff;
}
.step-complete .step-number {
    background: #16a34a;
    color: #ffffff;
}
.step-pending .step-number {
    background: #f1f5f9;
    color: #94a3b8;
}
.sequence-step .step-label {
    font-size: 0.85rem;
    font-weight: 500;
    color: #334155;
}

/* ─── Spacers ─── */
.spacer-sm { margin-top: 0.2rem; }
.spacer-md { margin-top: 0.4rem; }
.spacer-lg { margin-top: 0.6rem; }

/* ─── Plotly chart spacing ─── */
div[data-testid="stPlotlyChart"] {
    margin-bottom: 1rem;
}

/* ─── Fix Refresh button column alignment in subpages ─── */
div[data-testid="column"]:has(button[kind="primary"]) {
    display: flex;
    flex-direction: column;
    align-items: stretch;
    justify-content: flex-start;
    padding-top: 0.15rem;
    gap: 0.5rem;
}

/* ─── Dashboard section typography (used by mailback) ─── */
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

/* ─── Local metric card (used by mailback) ─── */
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
</style>
"""


def inject_unified_css() -> None:
    """Inject the unified dashboard CSS."""
    st.markdown(UNIFIED_CSS, unsafe_allow_html=True)
