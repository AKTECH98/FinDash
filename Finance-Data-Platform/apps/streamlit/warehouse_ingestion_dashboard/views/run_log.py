"""Run History page."""

from __future__ import annotations

import streamlit as st

from apps.streamlit.shared.db import connect_readonly, ensure_warehouse_db
from apps.streamlit.warehouse_ingestion_dashboard import components as dash_components
from apps.streamlit.warehouse_ingestion_dashboard.queries import (
    default_paths,
    describe_run_kind,
    fetch_all_runs,
    fetch_run_events,
    fetch_run_metrics_batch,
)
from services.ingestion.config import DEFAULT_LOGS_DIR


def render() -> None:
    st.subheader("Run History")
    st.caption(
        "Use filters to find failed or warning-heavy runs, then inspect the selected run below."
    )
    st.markdown('<div class="kpi-row-spacer"></div>', unsafe_allow_html=True)

    warehouse_db = ensure_warehouse_db(default_paths()["warehouse_db"])

    conn = connect_readonly(warehouse_db)
    try:
        runs = fetch_all_runs(conn)
        if not runs:
            st.info("No ingestion runs yet.")
            return

        kind_labels: dict[str, str] = {}
        for run in runs:
            kind_label = describe_run_kind(run)
            if kind_label == "Unknown":
                run_events = fetch_run_events(conn, run.run_id)
                kind_label = describe_run_kind(run, run_events)
            kind_labels[run.run_id] = kind_label

        metrics = fetch_run_metrics_batch(conn, runs)

        filter_col1, filter_col2, filter_col3, filter_col4 = st.columns(4)
        with filter_col1:
            status_filter = st.selectbox(
                "Status",
                ["All", "Success", "Failed", "Running"],
                key="history_status_filter",
            )
        with filter_col2:
            date_range = st.selectbox(
                "Date range",
                ["Last 7 days", "Last 30 days", "All"],
                key="history_date_range_filter",
            )
        with filter_col3:
            issues_filter = st.selectbox(
                "Has issues",
                ["All", "Errors only", "Warnings only", "Conflicts only"],
                key="history_issues_filter",
            )
        with filter_col4:
            search = st.text_input(
                "Search",
                placeholder="Run ID, mode, status…",
                key="history_search_filter",
            )

        filtered_runs = dash_components.filter_history_runs(
            runs,
            kind_labels,
            metrics,
            status_filter=status_filter,
            date_range=date_range,
            issues_filter=issues_filter,
            search=search,
        )

        st.markdown('<div class="kpi-row-spacer"></div>', unsafe_allow_html=True)
        dash_components.render_run_history_table(filtered_runs, kind_labels, metrics)

        if not filtered_runs:
            return

        st.markdown('<div class="kpi-row-spacer"></div>', unsafe_allow_html=True)

        run_labels = {
            run.run_id: dash_components.format_run_option(run, kind_labels[run.run_id])
            for run in filtered_runs
        }
        filtered_run_ids = {run.run_id for run in filtered_runs}
        default_run_id = st.session_state.get("selected_run_id", filtered_runs[0].run_id)
        if default_run_id not in filtered_run_ids:
            default_run_id = filtered_runs[0].run_id

        default_index = next(
            (index for index, run in enumerate(filtered_runs) if run.run_id == default_run_id),
            0,
        )

        selected_label = st.selectbox(
            "Selected run",
            options=[run_labels[run.run_id] for run in filtered_runs],
            index=default_index,
            help="Choose a run to inspect summary, files, charts, and event log.",
        )
        run_id = next(rid for rid, label in run_labels.items() if label == selected_label)
        st.session_state["selected_run_id"] = run_id

        selected_run = next(run for run in filtered_runs if run.run_id == run_id)
        kind_label = kind_labels[run_id]

        st.markdown('<div class="kpi-row-spacer"></div>', unsafe_allow_html=True)
        dash_components.render_run_history_detail(conn, selected_run, kind_label)

        log_path = DEFAULT_LOGS_DIR / f"run_{run_id}.log"
        with st.expander("Raw log file"):
            if log_path.is_file():
                st.code(log_path.read_text(encoding="utf-8"), language="text")
            else:
                st.info("Log file not found on disk.")
    finally:
        conn.close()
