"""Mailback page — wraps the existing mailback dashboard tabs.

This page embeds into the unified dashboard and renders the same 4-tab
layout as the standalone mailback dashboard, without calling
``st.set_page_config`` (the unified app.py handles that).
"""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

_ROOT = Path(__file__).resolve().parents[4]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))


# ── Stale module invalidation (same as standalone app) ────────────────────
def _invalidate_stale_mailback_modules() -> None:
    """Drop cached mailback modules after code changes (Streamlit reruns)."""
    stale = False
    progress_mod = sys.modules.get("services.mailback.pipeline.progress")
    if progress_mod is not None and not hasattr(
        getattr(progress_mod, "PipelineProgress", None), "files_matched"
    ):
        stale = True
    db_mod = sys.modules.get("services.mailback.storage.report_database")
    if db_mod is not None and not hasattr(db_mod.ReportDB, "append_downloaded_path"):
        stale = True
    config_mod = sys.modules.get("services.mailback.config")
    if config_mod is not None and not hasattr(config_mod, "S3_RUNS_PREFIX"):
        stale = True
    run_summary_mod = sys.modules.get("services.mailback.aws.run_summary")
    if run_summary_mod is not None and not hasattr(run_summary_mod, "list_local_runs"):
        stale = True
    queries_mod = sys.modules.get("services.mailback.queries.dashboard_queries")
    if queries_mod is not None and not hasattr(
        queries_mod, "query_report_metadata_for_messages"
    ):
        stale = True
    preview_mod = sys.modules.get("services.mailback.use_cases.get_email_preview_rows")
    if preview_mod is not None and not hasattr(preview_mod, "enrich_preview_rows_from_db"):
        stale = True
    if stale:
        for name in list(sys.modules):
            if name == "services.mailback.config" or name.startswith("services.mailback."):
                del sys.modules[name]
        for name in list(sys.modules):
            if name.startswith("apps.streamlit.mailback_dashboard.mailback"):
                sys.modules.pop(name, None)


_invalidate_stale_mailback_modules()

from apps.streamlit.mailback_dashboard import components
from apps.streamlit.mailback_dashboard.mailback.lambda_dashboard import (
    clear_manifest_cache,
    render_lambda_dashboard,
)
from apps.streamlit.mailback_dashboard.mailback.command_center_tab import (
    clear_command_center_cache,
    render_command_center_tab,
)
from apps.streamlit.mailback_dashboard.mailback.email_preview_tab import (
    clear_email_preview_cache,
    render_email_preview_tab,
)
from apps.streamlit.mailback_dashboard.mailback.local_reports_tab import (
    render_local_reports_tab,
    _load_local_overview,
)
from apps.streamlit.mailback_dashboard.styles import inject_app_header_css, inject_main_css
from services.mailback.pipeline.progress import PipelineProgress
from services.mailback.use_cases.run_local_sync import run_local_mailback_sync


# ── Inject mailback-specific CSS ─────────────────────────────────────────
inject_app_header_css()
inject_main_css()


# ── Live progress callback ────────────────────────────────────────────────
def _update_live_ui(
    p: PipelineProgress,
    progress_bar,
    loaders_placeholder,
) -> None:
    fraction = p.local_overall_fraction if p.sync_phase else 0.0
    progress_bar.progress(max(0.0, min(1.0, fraction)))
    with loaders_placeholder.container():
        components.render_sync_loaders(p)


def _reload_mailback_pipeline():
    import importlib

    import services.mailback.config as config_mod

    importlib.reload(config_mod)
    keep = {"services.mailback", "services.mailback.config"}
    for name in list(sys.modules):
        if name.startswith("services.mailback.") and name not in keep:
            del sys.modules[name]
    for name in list(sys.modules):
        if name.startswith("apps.streamlit.mailback_dashboard.mailback"):
            sys.modules.pop(name, None)
    _invalidate_stale_mailback_modules()


def _run_local_sync() -> dict:
    _reload_mailback_pipeline()
    st.markdown("**Refresh in progress**")
    progress_bar = st.progress(0.0)
    loaders_placeholder = st.empty()

    summary = run_local_mailback_sync(
        on_progress=lambda p: _update_live_ui(p, progress_bar, loaders_placeholder),
    )
    return summary


def _render_refresh_success_banner() -> None:
    summary = st.session_state.get("last_run") or {}
    downloaded = summary.get("files_downloaded", 0)
    extracted = summary.get("files_extracted", 0)
    failed = summary.get("files_failed", 0)
    st.success(
        f"Refresh completed. {downloaded} files downloaded, "
        f"{extracted} extracted, {failed} failed."
    )


def _render_refresh_failure_banner() -> None:
    st.warning("Refresh failed. Local catalog may be partially updated.")
    if err := st.session_state.get("last_pipeline_error"):
        with st.expander("Show error details"):
            st.code(err)


def _show_refresh_result_banners() -> None:
    notify = st.session_state.pop("refresh_notify", None)
    if notify == "success":
        _render_refresh_success_banner()
        st.toast("Refresh completed", icon="✅")
        return
    if notify == "failure":
        _render_refresh_failure_banner()
        st.toast("Refresh failed", icon="⚠️")
        return
    if st.session_state.get("pipeline_busy"):
        return
    if st.session_state.get("last_pipeline_error"):
        _render_refresh_failure_banner()
    elif st.session_state.get("last_run"):
        _render_refresh_success_banner()


# ── Pipeline state init ───────────────────────────────────────────────────
if "pipeline_busy" not in st.session_state:
    st.session_state.pipeline_busy = False

# ── Header ────────────────────────────────────────────────────────────────
st.markdown('<div class="app-header-block">', unsafe_allow_html=True)
header_title, header_action = st.columns([5, 1])
with header_title:
    st.markdown(
        """
        <div class="app-header-title">
            <h1>📊 Mailback Dashboard</h1>
            <p>Monitor Lambda S3 downloads, local report sync, and email analytics</p>
            <div class="app-header-accent"></div>
        </div>
        """,
        unsafe_allow_html=True,
    )
with header_action:
    refresh_label = (
        "Refreshing…" if st.session_state.get("pipeline_busy", False) else "Refresh"
    )
    if st.button(
        refresh_label,
        type="primary",
        key="refresh_btn_unified",
        disabled=st.session_state.get("pipeline_busy", False),
        help="Pull new files from S3, extract ZIPs locally, and update reports.db",
    ):
        st.session_state.pipeline_busy = True
        st.session_state.start_pipeline = True
        st.rerun()
    components.render_broker_code_filter()
st.markdown("</div>", unsafe_allow_html=True)

# ── Refresh pipeline panel ────────────────────────────────────────────────
_refresh_panel_visible = (
    st.session_state.get("pipeline_busy")
    or st.session_state.get("last_run")
    or st.session_state.get("last_pipeline_error")
    or st.session_state.get("refresh_notify")
)

if _refresh_panel_visible:
    with st.container(border=True):
        if st.session_state.pop("start_pipeline", False):
            try:
                st.session_state["last_run"] = _run_local_sync()
                st.session_state.pop("last_pipeline_error", None)
                st.session_state["refresh_notify"] = "success"
                _load_local_overview.clear()
                clear_command_center_cache()
                components.clear_distributor_mailbox_filter_cache()
                clear_manifest_cache()
                clear_email_preview_cache()
            except Exception as exc:
                st.session_state["last_pipeline_error"] = str(exc)
                st.session_state["refresh_notify"] = "failure"
            finally:
                st.session_state.pipeline_busy = False
            st.rerun()
        else:
            _show_refresh_result_banners()

# ── Tabs ──────────────────────────────────────────────────────────────────
tab_command, tab_lambda, tab_local, tab_email = st.tabs(
    ["Command Center", "Lambda runs", "Local Catalog", "Email Inspector"]
)

with tab_command:
    render_command_center_tab()

with tab_lambda:
    render_lambda_dashboard()

with tab_local:
    render_local_reports_tab()

with tab_email:
    render_email_preview_tab()
