"""Command Center page — read-only operations overview."""

from __future__ import annotations

import streamlit as st

from apps.streamlit.shared.components import render_kpi_row
from apps.streamlit.shared.db import connect_readonly, ensure_warehouse_db
from apps.streamlit.warehouse_ingestion_dashboard import components as dash_components
from apps.streamlit.warehouse_ingestion_dashboard.queries import (
    default_paths,
    describe_run_kind,
    fetch_all_runs,
    fetch_run_event_stats,
    fetch_run_events,
    poll_run_progress,
)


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
            "Ingestion is currently running. Progress appears in the run dialog on "
            "**Run Ingestion**; check back here when the run finishes."
        )
        return

    if latest_status == "failed":
        st.warning("Latest run failed. Open **Run History** for the full event log and raw log file.")

    if error_count > 0:
        st.warning(
            f"Latest run has {error_count} ERROR event(s). Inspect the event log in **Run History**."
        )

    if warn_count > 0:
        st.info(f"Latest run has {warn_count} WARN event(s). Review warnings in **Run History**.")

    if conflicts > 0:
        st.info(f"Latest run recorded {conflicts} conflict(s). Review run details in **Run History**.")

    if (
        latest_status == "success"
        and error_count == 0
        and warn_count == 0
        and conflicts == 0
    ):
        st.success("Latest run completed successfully with no warnings, errors, or conflicts.")


def render() -> None:
    st.subheader("Command Center")
    st.caption("Read-only snapshot of the most recent warehouse ingestion activity.")
    st.markdown('<div class="kpi-row-spacer"></div>', unsafe_allow_html=True)

    warehouse_db = ensure_warehouse_db(default_paths()["warehouse_db"])

    conn = connect_readonly(warehouse_db)
    try:
        runs = fetch_all_runs(conn)
        latest = runs[0] if runs else None
        last_success = next((run for run in runs if run.status == "success"), None)
        last_failed = next((run for run in runs if run.status == "failed"), None)

        if not latest:
            st.info("No ingestion runs recorded yet. Use **Run Ingestion** to start the first run.")
            _render_inspection_hints(
                has_runs=False,
                latest_status=None,
                warn_count=0,
                error_count=0,
                conflicts=0,
            )
            return

        progress = poll_run_progress(conn, latest.run_id)
        event_stats = fetch_run_event_stats(conn, latest.run_id)
        kind_label = describe_run_kind(latest)
        if kind_label == "Unknown":
            events = fetch_run_events(conn, latest.run_id)
            kind_label = describe_run_kind(latest, events)

        is_running = latest.status == "running"
        duration_label = "In progress" if is_running else dash_components.format_run_duration(latest)

        render_kpi_row(
            [
                ("Latest run status", latest.status),
                (
                    "Last successful run",
                    dash_components.format_run_timestamp(last_success.started_at)
                    if last_success
                    else "—",
                ),
                (
                    "Last failed run",
                    dash_components.format_run_timestamp(last_failed.started_at)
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
            st.subheader("Latest Run")
            dash_components.render_run_kind_badge(kind_label, latest.trigger_mode)
            if is_running and progress.latest_message:
                st.caption(f"Live update ({progress.latest_level}): {progress.latest_message}")
            elif is_running:
                st.caption("Run is active. Metrics update when the run completes.")
            st.markdown('<div class="kpi-row-spacer"></div>', unsafe_allow_html=True)
            render_kpi_row(
                [
                    ("Started at", dash_components.format_run_timestamp(latest.started_at)),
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
