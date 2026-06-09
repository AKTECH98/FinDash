"""Unified Command Center — combined operations overview and run launcher.

Shows health summaries for both Mailback and Ingestion services,
plus action buttons to run either or both in sequence.
"""

from __future__ import annotations

import sys
import html as html_mod
from pathlib import Path

import streamlit as st

_ROOT = Path(__file__).resolve().parents[4]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))


# ── Stale module invalidation (identical to mailback page) ────────────────
def _invalidate_stale_mailback_modules() -> None:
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

# ── Imports — Mailback ────────────────────────────────────────────────────
from apps.streamlit.mailback_dashboard import components as mb_components
from apps.streamlit.mailback_dashboard.mailback.command_center_tab import (
    clear_command_center_cache as mb_clear_command_center_cache,
    _load_latest_lambda_run,
    _load_lambda_manifest_frames,
    _lambda_pipeline_health_metrics,
    _local_catalog_health_metrics,
    _load_catalog_failed_count,
    _render_metric_cards,
)
from apps.streamlit.mailback_dashboard.mailback.lambda_dashboard import (
    clear_manifest_cache,
)
from apps.streamlit.mailback_dashboard.mailback.email_preview_tab import (
    clear_email_preview_cache,
)
from apps.streamlit.mailback_dashboard.mailback.local_reports_tab import (
    _load_local_overview,
)
from apps.streamlit.mailback_dashboard.styles import inject_main_css
from services.mailback.pipeline.progress import PipelineProgress
from services.mailback.use_cases.run_local_sync import run_local_mailback_sync
from services.mailback.manifest.dashboard_store import (
    format_manifest_datetime,
    run_select_label,
)
from services.mailback.use_cases.pipeline_health import (
    latest_run_email_metrics,
)

# ── Imports — Ingestion ───────────────────────────────────────────────────
from apps.streamlit.shared.components import render_kpi_row
from apps.streamlit.shared.db import connect_readonly, ensure_warehouse_db
from apps.streamlit.warehouse_ingestion_dashboard import components as wh_components
from apps.streamlit.warehouse_ingestion_dashboard.queries import (
    default_paths,
    describe_run_kind,
    fetch_all_runs,
    fetch_run_event_stats,
    fetch_run_events,
    poll_run_progress,
)
from apps.streamlit.warehouse_ingestion_dashboard.report_filters import render_report_filters
from apps.streamlit.warehouse_ingestion_dashboard.run_modal import (
    arm_run_modal,
    clear_run_modal,
    init_run_modal_state,
    is_run_modal_armed,
    reconcile_stale_run_modal,
    show_run_modal,
)
from apps.streamlit.warehouse_ingestion_dashboard.run_scope import resolve_run_scope
from apps.streamlit.warehouse_ingestion_dashboard.runner import (
    RunState,
    _find_active_run_id,
    is_running,
    start_run,
)
from services.ingestion.catalog.reports import ReportFileRow
from services.ingestion.config import DEFAULT_KFINTECH_SCHEME_MASTER
from services.ingestion.pipeline.config import OrchestratorConfig


# ═══════════════════════════════════════════════════════════════════════════
# Session state initialisation
# ═══════════════════════════════════════════════════════════════════════════

_SESSION_DEFAULTS: dict[str, object] = {
    "pipeline_busy": False,
    "unified_mode": None,        # None | "mailback" | "ingestion" | "both"
    "unified_seq_phase": None,   # None | "mailback_running" | "ingestion_config" | "ingestion_running"
    "run_state": RunState(),
}

for _key, _default in _SESSION_DEFAULTS.items():
    if _key not in st.session_state:
        st.session_state[_key] = _default

init_run_modal_state()


# ═══════════════════════════════════════════════════════════════════════════
# Mailback helpers
# ═══════════════════════════════════════════════════════════════════════════

def _reload_mailback_pipeline() -> None:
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


def _update_live_ui(p: PipelineProgress, progress_bar, loaders_placeholder) -> None:
    fraction = p.local_overall_fraction if p.sync_phase else 0.0
    progress_bar.progress(max(0.0, min(1.0, fraction)))
    with loaders_placeholder.container():
        mb_components.render_sync_loaders(p)


def _run_mailback_sync() -> dict:
    _reload_mailback_pipeline()
    st.markdown("**Mailback refresh in progress…**")
    progress_bar = st.progress(0.0)
    loaders_placeholder = st.empty()
    summary = run_local_mailback_sync(
        on_progress=lambda p: _update_live_ui(p, progress_bar, loaders_placeholder),
    )
    return summary


def _clear_mailback_caches() -> None:
    _load_local_overview.clear()
    mb_clear_command_center_cache()
    mb_components.clear_distributor_mailbox_filter_cache()
    clear_manifest_cache()
    clear_email_preview_cache()


# ═══════════════════════════════════════════════════════════════════════════
# Ingestion helpers
# ═══════════════════════════════════════════════════════════════════════════

def _build_ingestion_config(
    warehouse_db: Path,
    reports_db: Path,
    downloads_root: Path,
    run_mode: str,
    single_stage: int,
    multi_stages: list[int],
    filter_brokers: list[str],
    filter_reports: list[str],
    filtered_files: list[ReportFileRow],
    selected_message_ids: list[str],
    strict: bool,
) -> OrchestratorConfig:
    stage = None
    stages = None
    if run_mode == "Single stage":
        stage = single_stage
    elif run_mode == "Multiple stages":
        stages = tuple(sorted(multi_stages)) if multi_stages else None

    brokers, message_ids = resolve_run_scope(
        filter_brokers,
        filter_reports,
        filtered_files,
        selected_message_ids,
    )

    return OrchestratorConfig(
        warehouse_db=warehouse_db,
        reports_db=reports_db,
        downloads_root=downloads_root,
        brokers=brokers,
        message_ids=message_ids,
        stage=stage,
        stages=stages,
        strict=strict,
        trigger_mode="streamlit",
    )


# ═══════════════════════════════════════════════════════════════════════════
# RENDER
# ═══════════════════════════════════════════════════════════════════════════

# Inject mailback styles needed for the health sections
inject_main_css()

# ── Header ────────────────────────────────────────────────────────────────
st.markdown(
    """
    <div class="unified-header">
        <h1>🏦 Finance Data Platform</h1>
        <p>Unified Command Center — monitor and run Mailback &amp; Ingestion pipelines</p>
        <div class="unified-accent"></div>
    </div>
    """,
    unsafe_allow_html=True,
)

# ── Action buttons ────────────────────────────────────────────────────────
st.markdown('<div class="kpi-row-spacer"></div>', unsafe_allow_html=True)

col_mb, col_ing, col_both = st.columns(3, gap="medium")

_is_busy = (
    st.session_state.get("pipeline_busy")
    or is_running(st.session_state.get("run_state", RunState()))
    or st.session_state.get("unified_seq_phase") is not None
)

with col_mb:
    st.markdown(
        """
        <div class="action-card action-card-mailback">
            <span class="action-icon">📊</span>
            <p class="action-title">Mailback Refresh</p>
            <p class="action-desc">Pull files from S3, extract ZIPs, update reports.db</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if st.button(
        "Run Mailback",
        type="primary",
        key="btn_run_mailback",
        disabled=bool(_is_busy),
        use_container_width=True,
    ):
        st.session_state.unified_mode = "mailback"
        st.session_state.pipeline_busy = True
        st.session_state.start_pipeline = True
        st.rerun()

with col_ing:
    st.markdown(
        """
        <div class="action-card action-card-ingestion">
            <span class="action-icon">📥</span>
            <p class="action-title">Run Ingestion</p>
            <p class="action-desc">Process report files into the warehouse database</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if st.button(
        "Run Ingestion",
        type="primary",
        key="btn_run_ingestion",
        disabled=bool(_is_busy),
        use_container_width=True,
    ):
        st.session_state.unified_mode = "ingestion"
        arm_run_modal()
        st.rerun()

with col_both:
    st.markdown(
        """
        <div class="action-card action-card-both">
            <span class="action-icon">🔗</span>
            <p class="action-title">Run Both (Sequence)</p>
            <p class="action-desc">Mailback Refresh first, then Ingestion</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if st.button(
        "Run Both",
        type="primary",
        key="btn_run_both",
        disabled=bool(_is_busy),
        use_container_width=True,
    ):
        st.session_state.unified_mode = "both"
        st.session_state.unified_seq_phase = "mailback_running"
        st.session_state.pipeline_busy = True
        st.session_state.start_pipeline = True
        st.rerun()

# ── Mailback pipeline execution panel ─────────────────────────────────────
_mailback_pipeline_visible = (
    st.session_state.get("pipeline_busy")
    or st.session_state.get("last_run")
    or st.session_state.get("last_pipeline_error")
    or st.session_state.get("refresh_notify")
)

if _mailback_pipeline_visible:
    with st.container(border=True):
        if st.session_state.pop("start_pipeline", False):
            try:
                st.session_state["last_run"] = _run_mailback_sync()
                st.session_state.pop("last_pipeline_error", None)
                st.session_state["refresh_notify"] = "success"
                _clear_mailback_caches()
            except Exception as exc:
                st.session_state["last_pipeline_error"] = str(exc)
                st.session_state["refresh_notify"] = "failure"
            finally:
                st.session_state.pipeline_busy = False

            # If "Run Both" mode — proceed to ingestion
            if st.session_state.get("unified_mode") == "both":
                if st.session_state.get("refresh_notify") == "success":
                    st.session_state.unified_seq_phase = "ingestion_config"
                    arm_run_modal()
                else:
                    # Mailback failed — abort sequence
                    st.session_state.unified_seq_phase = None
                    st.session_state.unified_mode = None
            st.rerun()
        else:
            # Show result banners
            notify = st.session_state.pop("refresh_notify", None)
            if notify == "success":
                summary = st.session_state.get("last_run") or {}
                downloaded = summary.get("files_downloaded", 0)
                extracted = summary.get("files_extracted", 0)
                failed = summary.get("files_failed", 0)
                st.success(
                    f"✅ Mailback refresh completed — {downloaded} files downloaded, "
                    f"{extracted} extracted, {failed} failed."
                )
                if st.session_state.get("unified_seq_phase") == "ingestion_config":
                    st.info("Proceeding to Ingestion configuration…")
            elif notify == "failure":
                st.warning("⚠️ Mailback refresh failed. Local catalog may be partially updated.")
                if err := st.session_state.get("last_pipeline_error"):
                    with st.expander("Show error details"):
                        st.code(err)
            elif st.session_state.get("pipeline_busy"):
                pass  # Still running
            elif st.session_state.get("last_pipeline_error"):
                st.warning("⚠️ Mailback refresh failed.")
                if err := st.session_state.get("last_pipeline_error"):
                    with st.expander("Show error details"):
                        st.code(err)
            elif st.session_state.get("last_run"):
                summary = st.session_state.get("last_run") or {}
                downloaded = summary.get("files_downloaded", 0)
                extracted = summary.get("files_extracted", 0)
                failed = summary.get("files_failed", 0)
                st.success(
                    f"✅ Mailback refresh completed — {downloaded} files downloaded, "
                    f"{extracted} extracted, {failed} failed."
                )

# ── Ingestion run modal (for "Run Ingestion" and "Run Both") ──────────────
reconcile_stale_run_modal()

if is_run_modal_armed():
    paths = default_paths()
    warehouse_db = ensure_warehouse_db(paths["warehouse_db"])
    reports_db = paths["reports_db"]
    downloads_root = paths["downloads_root"]
    state: RunState = st.session_state.run_state

    # Render the ingestion config inside the modal
    # We need to provide default values for the run dialog
    if "wh_cc_run_mode" not in st.session_state:
        st.session_state.wh_cc_run_mode = "Full (auto)"

    result = show_run_modal(
        warehouse_db=warehouse_db,
        reports_db=reports_db,
        downloads_root=downloads_root,
        phase=st.session_state.wh_run_modal_phase,
        run_id=state.run_id,
        state=state,
        run_mode="Full (auto)",
        single_stage=1,
        multi_stages=[1, 2, 3],
        filter_brokers=[],
        filter_reports=[],
        filtered_files=[],
        selected_message_ids=[],
        strict=False,
        build_config_fn=_build_ingestion_config,
        start_run_fn=start_run,
    )
    if result == "cancel" or result is None:
        clear_run_modal()
        st.session_state.unified_seq_phase = None
        st.session_state.unified_mode = None
        st.rerun()
    elif result in {"success", "failed"}:
        clear_run_modal()
        st.session_state.unified_seq_phase = None
        st.session_state.unified_mode = None
        if result == "success":
            st.toast("Ingestion completed", icon="✅")
        else:
            st.toast("Ingestion failed", icon="⚠️")
        st.session_state.run_state = RunState()
        st.rerun()

# ── Divider ───────────────────────────────────────────────────────────────
st.markdown('<div class="kpi-row-spacer"></div>', unsafe_allow_html=True)
st.divider()

# ═══════════════════════════════════════════════════════════════════════════
# MAILBACK HEALTH SECTION
# ═══════════════════════════════════════════════════════════════════════════

st.markdown(
    """
    <div class="service-section-header mailback-section">
        <h3>📊 Mailback Pipeline</h3>
        <span class="section-badge badge-mailback">SERVICE</span>
    </div>
    """,
    unsafe_allow_html=True,
)


def _render_mailback_health() -> None:
    """Render the mailback health summary (latest run + pipeline health rings)."""
    broker_key: tuple[str, ...] = ()   # All brokers for unified view

    # Latest Lambda run
    latest = _load_latest_lambda_run()
    emails_df, _files_df = _load_lambda_manifest_frames()
    run_metrics: dict[str, int] = {}
    if latest is not None:
        run_metrics = latest_run_email_metrics(latest, emails_df)

    with st.container(border=True):
        left_col, right_col = st.columns([2, 1], gap="small")

        with left_col:
            mb_components.render_chart_header("Latest Lambda run")
            mb_components.render_section_caption("Newest run manifest by finish time")

            from services.mailback.aws.run_summary import local_runs_dir
            folder = str(local_runs_dir())
            root = Path(folder)

            if not root.is_dir():
                st.warning(f"Run manifests folder not found: `{folder}`.")
            elif latest is None:
                st.info(f"No `.json` run manifests in `{folder}`.")
            else:
                run_status = str(latest.get("run_status") or "success")
                started_at = format_manifest_datetime(latest.get("started_at"))
                finished_at = format_manifest_datetime(latest.get("finished_at"))
                label = run_select_label(latest)

                status_col, started_col, finished_col = st.columns(3)
                with status_col:
                    if run_status == "failed":
                        st.warning("Status: **Failed**")
                    else:
                        st.success(f"Status: **{run_status.title()}**")
                with started_col:
                    st.metric("Started", started_at)
                with finished_col:
                    st.metric("Finished", finished_at)

                mb_components.render_section_caption(label)

                _render_metric_cards(
                    [
                        ("Emails scanned", run_metrics.get("emails_scanned", 0), "📨"),
                        ("Downloaded", run_metrics.get("downloaded", 0), "⬇️"),
                        ("Failed", run_metrics.get("failed", 0), "⚠️"),
                        ("Already in S3", run_metrics.get("already_in_s3", 0), "☁️"),
                        ("No content", run_metrics.get("no_content", 0), "📭"),
                    ],
                    columns=5,
                )

        with right_col:
            mb_components.render_chart_column_header("Outcomes", "Latest run breakdown")
            mb_components.render_lambda_run_outcome_chart(
                downloaded=run_metrics.get("downloaded", 0),
                failed=run_metrics.get("failed", 0),
                already_in_s3=run_metrics.get("already_in_s3", 0),
                no_content=run_metrics.get("no_content", 0),
            )

    # Pipeline health ring
    kpis, downloaded, failed, pct = _lambda_pipeline_health_metrics()
    with st.container(border=True):
        left_col, right_col = st.columns([2, 1], gap="small")
        with left_col:
            mb_components.render_chart_header("Lambda pipeline health")
            mb_components.render_section_caption("Aggregate file outcomes across all Lambda run manifests")
            _render_metric_cards(
                [
                    ("Total files", kpis.get("total_files", 0), "📁"),
                    ("Downloaded", kpis.get("downloaded", 0), "⬇️"),
                    ("Skipped S3", kpis.get("skipped_s3", 0), "☁️"),
                    ("Failed", kpis.get("failed", 0), "⚠️"),
                ],
                columns=4,
            )
        with right_col:
            mb_components.render_chart_column_header("Health", "Download success")
            mb_components.render_pipeline_health_ring(
                success_count=downloaded,
                failure_count=failed,
                success_pct=pct,
                center_label="Downloaded",
            )

    # Local catalog health ring
    try:
        local_kpis, _, _, _, _ = _load_local_overview(broker_key)
        catalog_failed = _load_catalog_failed_count(broker_key)
        local_extracted, local_failed, local_pct = _local_catalog_health_metrics(broker_key)

        with st.container(border=True):
            left_col, right_col = st.columns([2, 1], gap="small")
            with left_col:
                mb_components.render_chart_header("Local catalog health")
                mb_components.render_section_caption(
                    "Summary of cataloged report files (excludes no-content rows)"
                )
                _render_metric_cards(
                    [
                        ("Total files", local_kpis.get("total_files", 0), "📁"),
                        ("CAMS files", local_kpis.get("cams_files", 0), "📄"),
                        ("KFintech files", local_kpis.get("kfintech_files", 0), "📄"),
                        ("Failed", catalog_failed, "⚠️"),
                    ],
                    columns=4,
                )
            with right_col:
                mb_components.render_chart_column_header("Health", "Extraction success")
                mb_components.render_pipeline_health_ring(
                    success_count=local_extracted,
                    failure_count=local_failed,
                    success_pct=local_pct,
                    center_label="Extracted",
                )
    except Exception:
        st.caption("Local catalog not available yet.")


try:
    _render_mailback_health()
except Exception as exc:
    st.warning(f"Could not load Mailback health data: {exc}")
    st.caption("Run a Mailback Refresh to populate the dashboard.")


# ═══════════════════════════════════════════════════════════════════════════
# INGESTION HEALTH SECTION
# ═══════════════════════════════════════════════════════════════════════════

st.markdown('<div class="kpi-row-spacer"></div>', unsafe_allow_html=True)
st.markdown(
    """
    <div class="service-section-header ingestion-section">
        <h3>📥 Warehouse Ingestion</h3>
        <span class="section-badge badge-ingestion">SERVICE</span>
    </div>
    """,
    unsafe_allow_html=True,
)


def _render_ingestion_health() -> None:
    """Render the ingestion health summary (latest run KPIs + hints)."""
    paths = default_paths()
    warehouse_db = ensure_warehouse_db(paths["warehouse_db"])

    conn = connect_readonly(warehouse_db)
    try:
        runs = fetch_all_runs(conn)
        latest = runs[0] if runs else None
        last_success = next((r for r in runs if r.status == "success"), None)
        last_failed = next((r for r in runs if r.status == "failed"), None)

        if not latest:
            st.info("No ingestion runs recorded yet. Use **Run Ingestion** to start the first run.")
            return

        progress = poll_run_progress(conn, latest.run_id)
        event_stats = fetch_run_event_stats(conn, latest.run_id)
        kind_label = describe_run_kind(latest)
        if kind_label == "Unknown":
            events = fetch_run_events(conn, latest.run_id)
            kind_label = describe_run_kind(latest, events)

        is_running_now = latest.status == "running"
        duration_label = "In progress" if is_running_now else wh_components.format_run_duration(latest)

        render_kpi_row(
            [
                ("Latest run status", latest.status),
                (
                    "Last successful run",
                    wh_components.format_run_timestamp(last_success.started_at)
                    if last_success
                    else "—",
                ),
                (
                    "Last failed run",
                    wh_components.format_run_timestamp(last_failed.started_at)
                    if last_failed
                    else "—",
                ),
            ],
            max_columns=3,
        )
        render_kpi_row(
            [
                ("Files processed (latest)", str(progress.file_count)),
                ("Rows inserted (latest)", str(progress.rows_inserted)),
                ("Rows updated (latest)", str(progress.rows_updated)),
            ],
            max_columns=3,
        )
        render_kpi_row(
            [
                ("Conflicts (latest)", str(progress.conflicts)),
                ("WARN count (latest)", str(event_stats.get("WARN", 0))),
                ("ERROR count (latest)", str(event_stats.get("ERROR", 0))),
            ],
            max_columns=3,
        )
        st.caption("Summary cards reflect the most recent run, not lifetime totals.")

        st.markdown('<div class="kpi-row-spacer"></div>', unsafe_allow_html=True)
        with st.container(border=True):
            st.subheader("Latest Ingestion Run")
            wh_components.render_run_kind_badge(kind_label, latest.trigger_mode)
            if is_running_now and progress.latest_message:
                st.caption(f"Live update ({progress.latest_level}): {progress.latest_message}")
            elif is_running_now:
                st.caption("Run is active. Metrics update when the run completes.")
            st.markdown('<div class="kpi-row-spacer"></div>', unsafe_allow_html=True)
            render_kpi_row(
                [
                    ("Started at", wh_components.format_run_timestamp(latest.started_at)),
                    ("Duration", duration_label),
                    ("Status", latest.status),
                    ("Files", str(progress.file_count)),
                ],
                max_columns=4,
            )
            render_kpi_row(
                [
                    ("Rows inserted", str(progress.rows_inserted)),
                    ("Rows updated", str(progress.rows_updated)),
                    ("Conflicts", str(progress.conflicts)),
                ],
                max_columns=3,
            )

        # Inspection hints
        st.markdown('<div class="kpi-row-spacer"></div>', unsafe_allow_html=True)
        _render_inspection_hints(
            has_runs=True,
            latest_status=latest.status,
            warn_count=event_stats.get("WARN", 0),
            error_count=event_stats.get("ERROR", 0),
            conflicts=progress.conflicts,
        )
    finally:
        conn.close()


def _render_inspection_hints(
    *,
    has_runs: bool,
    latest_status: str | None,
    warn_count: int,
    error_count: int,
    conflicts: int,
) -> None:
    st.subheader("What to inspect next")

    if not has_runs:
        st.info("No ingestion runs yet. Start with **Run Ingestion**.")
        return

    if latest_status == "running":
        st.info(
            "Ingestion is currently running. Check back here when the run finishes."
        )
        return

    if latest_status == "failed":
        st.warning("Latest run failed. Navigate to **📥 Ingestion → Run History** for the full event log.")

    if error_count > 0:
        st.warning(
            f"Latest run has {error_count} ERROR event(s). Inspect the event log in **📥 Ingestion → Run History**."
        )

    if warn_count > 0:
        st.info(f"Latest run has {warn_count} WARN event(s). Review warnings in **📥 Ingestion → Run History**.")

    if conflicts > 0:
        st.info(f"Latest run recorded {conflicts} conflict(s). Review run details in **📥 Ingestion → Run History**.")

    if (
        latest_status == "success"
        and error_count == 0
        and warn_count == 0
        and conflicts == 0
    ):
        st.success("Latest run completed successfully with no warnings, errors, or conflicts.")


try:
    _render_ingestion_health()
except Exception as exc:
    st.warning(f"Could not load Ingestion health data: {exc}")
    st.caption("Run an Ingestion to populate the dashboard.")
