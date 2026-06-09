"""Run ingestion page."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from apps.streamlit.shared.db import ensure_warehouse_db
from apps.streamlit.warehouse_ingestion_dashboard.queries import default_paths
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


def _init_state() -> None:
    if "run_state" not in st.session_state:
        st.session_state.run_state = RunState()
    init_run_modal_state()


def _build_config(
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


def _run_button_active(state: RunState, warehouse_db: Path) -> bool:
    if is_running(state):
        return True
    return _find_active_run_id(warehouse_db, "streamlit") is not None


def render() -> None:
    _init_state()
    reconcile_stale_run_modal()

    paths = default_paths()
    warehouse_db = ensure_warehouse_db(paths["warehouse_db"])
    reports_db = paths["reports_db"]
    downloads_root = paths["downloads_root"]
    state: RunState = st.session_state.run_state
    run_active = _run_button_active(state, warehouse_db)

    header_col, action_col = st.columns([5, 1])
    with header_col:
        st.subheader("Run Ingestion")
        st.caption("Configure scope and launch a warehouse ingestion run.")
    with action_col:
        run_clicked = st.button(
            "Running…" if run_active else "Run",
            type="primary",
            disabled=run_active,
            use_container_width=True,
        )

    st.markdown('<div class="kpi-row-spacer"></div>', unsafe_allow_html=True)

    with st.container(border=True):
        left_col, right_col = st.columns([2, 3])

        with left_col:
            st.subheader("Configuration")
            st.caption(
                f"Warehouse: `{warehouse_db}` · Reports: `{reports_db}` · "
                f"KF scheme master: `{DEFAULT_KFINTECH_SCHEME_MASTER}`"
            )

            st.divider()

            run_mode = st.radio(
                "Run mode",
                ["Full (auto)", "Single stage", "Multiple stages"],
                index=0,
            )
            single_stage = 1
            multi_stages: list[int] = []
            if run_mode == "Single stage":
                single_stage = st.selectbox("Stage", [1, 2, 3], index=0)
            elif run_mode == "Multiple stages":
                multi_stages = st.multiselect("Stages", [1, 2, 3], default=[1, 2, 3])

            strict = st.checkbox("Strict FK (fail on violations)", value=False)

        with right_col:
            filter_brokers, filter_reports, filtered_files, selected_message_ids = (
                render_report_filters(reports_db, warehouse_db)
            )

    if run_clicked:
        arm_run_modal()
        st.rerun()

    if is_run_modal_armed():
        result = show_run_modal(
            warehouse_db=warehouse_db,
            reports_db=reports_db,
            downloads_root=downloads_root,
            phase=st.session_state.wh_run_modal_phase,
            run_id=state.run_id,
            state=state,
            run_mode=run_mode,
            single_stage=single_stage,
            multi_stages=multi_stages,
            filter_brokers=filter_brokers,
            filter_reports=filter_reports,
            filtered_files=filtered_files,
            selected_message_ids=selected_message_ids,
            strict=strict,
            build_config_fn=_build_config,
            start_run_fn=start_run,
        )
        if result == "cancel" or result is None:
            clear_run_modal()
            st.rerun()
        elif result in {"success", "failed"}:
            clear_run_modal()
            st.session_state.wh_switch_tab_index = 0
            if result == "success":
                st.toast("Ingestion completed", icon="✅")
            else:
                st.toast("Ingestion failed", icon="⚠️")
            st.session_state.run_state = RunState()
            st.rerun()

    if state.error:
        st.error(state.error)
