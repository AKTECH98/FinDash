"""Ingestion page — wraps the existing warehouse ingestion dashboard tabs.

This page embeds into the unified dashboard and renders the same 4-tab
layout as the standalone warehouse ingestion dashboard, without calling
``st.set_page_config`` (the unified app.py handles that).
"""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as st_components

_ROOT = Path(__file__).resolve().parents[4]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from apps.streamlit.warehouse_ingestion_dashboard.styles import inject_warehouse_css
from apps.streamlit.warehouse_ingestion_dashboard.views import (
    broker_coverage,
    command_center,
    run,
    run_log,
)

TAB_COMMAND_CENTER = "command_center"
TAB_RUN = "run"
TAB_HISTORY = "history"
TAB_COVERAGE = "coverage"

TAB_SWITCH_INDEX: dict[str, int] = {
    TAB_COMMAND_CENTER: 0,
    TAB_RUN: 1,
    TAB_HISTORY: 2,
    TAB_COVERAGE: 3,
}


def _activate_tab(index: int) -> None:
    st_components.html(
        f"""
        <script>
        (function() {{
            const doc = window.parent.document;
            const tabs = doc.querySelectorAll('button[data-baseweb="tab"]');
            const target = tabs[{index}];
            if (target) {{
                target.click();
            }}
        }})();
        </script>
        """,
        height=0,
    )


def _maybe_switch_tab() -> None:
    index = st.session_state.pop("wh_switch_tab_index", None)
    if index is not None:
        _activate_tab(int(index))


# ── Inject warehouse-specific CSS ─────────────────────────────────────────
inject_warehouse_css()

# ── Header ────────────────────────────────────────────────────────────────
st.markdown('<div class="app-header-block">', unsafe_allow_html=True)
st.markdown(
    """
    <div class="app-header-title">
        <h1>📥 Warehouse Ingestion</h1>
        <p>Configure runs, review history, and monitor broker coverage</p>
        <div class="app-header-accent"></div>
    </div>
    """,
    unsafe_allow_html=True,
)
st.markdown("</div>", unsafe_allow_html=True)

# ── Tabs ──────────────────────────────────────────────────────────────────
tab_command, tab_run, tab_history, tab_coverage = st.tabs(
    ["Command Center", "Run Ingestion", "Run History", "Broker Coverage"]
)
_maybe_switch_tab()

with tab_command:
    command_center.render()

with tab_run:
    run.render()

with tab_history:
    run_log.render()

with tab_coverage:
    broker_coverage.render()
