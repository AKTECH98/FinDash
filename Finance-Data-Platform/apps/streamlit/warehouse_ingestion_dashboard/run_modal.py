"""Unified Run Ingestion modal: Run Config confirmation then live progress."""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import streamlit as st

from apps.streamlit.shared.db import connect_readonly
from apps.streamlit.warehouse_ingestion_dashboard import components as dash_components
from apps.streamlit.warehouse_ingestion_dashboard.queries import poll_run_progress
from apps.streamlit.warehouse_ingestion_dashboard.runner import RunState
from services.ingestion.pipeline.config import OrchestratorConfig

PHASE_CONFIG = "config"
PHASE_PROGRESS = "progress"


def init_run_modal_state() -> None:
    if "wh_show_run_modal" not in st.session_state:
        st.session_state.wh_show_run_modal = False
    if "wh_run_modal_phase" not in st.session_state:
        st.session_state.wh_run_modal_phase = PHASE_CONFIG
    if "wh_run_modal_armed" not in st.session_state:
        st.session_state.wh_run_modal_armed = False


def arm_run_modal() -> None:
    st.session_state.wh_show_run_modal = True
    st.session_state.wh_run_modal_phase = PHASE_CONFIG
    st.session_state.wh_run_modal_armed = True


def clear_run_modal() -> None:
    st.session_state.wh_show_run_modal = False
    st.session_state.wh_run_modal_phase = PHASE_CONFIG
    st.session_state.wh_run_modal_armed = False


def is_run_modal_armed() -> bool:
    return bool(
        st.session_state.get("wh_show_run_modal")
        and st.session_state.get("wh_run_modal_armed")
    )


def reconcile_stale_run_modal() -> None:
    if st.session_state.get("wh_show_run_modal") and not st.session_state.get("wh_run_modal_armed"):
        st.session_state.wh_show_run_modal = False


def set_run_modal_phase(phase: str) -> None:
    st.session_state.wh_run_modal_phase = phase


@st.dialog("Run Ingestion", width="large")
def show_run_modal(
    *,
    warehouse_db: Path,
    reports_db: Path,
    downloads_root: Path,
    phase: str,
    run_id: str | None,
    state: RunState,
    run_mode: str,
    single_stage: int,
    multi_stages: list[int],
    filter_brokers: list[str],
    filter_reports: list[str],
    filtered_files: list,
    selected_message_ids: list[str],
    strict: bool,
    build_config_fn: Callable[..., OrchestratorConfig],
    start_run_fn: Callable[[OrchestratorConfig, RunState], Any],
) -> str:
    if phase == PHASE_CONFIG:
        dash_components.render_run_config_summary(
            run_mode=run_mode,
            single_stage=single_stage,
            multi_stages=multi_stages,
            filter_brokers=filter_brokers,
            filter_reports=filter_reports,
            filtered_files=filtered_files,
            selected_message_ids=selected_message_ids,
            strict=strict,
        )
        cancel_col, confirm_col = st.columns(2)
        with cancel_col:
            if st.button("Cancel", use_container_width=True, key="wh_run_modal_cancel"):
                return "cancel"
        with confirm_col:
            if st.button("Confirm Run", type="primary", use_container_width=True, key="wh_run_modal_confirm"):
                config = build_config_fn(
                    warehouse_db,
                    reports_db,
                    downloads_root,
                    run_mode,
                    single_stage,
                    multi_stages,
                    filter_brokers,
                    filter_reports,
                    filtered_files,
                    selected_message_ids,
                    strict,
                )
                try:
                    start_run_fn(config, state)
                    set_run_modal_phase(PHASE_PROGRESS)
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))
        st.stop()

    if not run_id:
        return "cancel"

    st.subheader("Ingestion in progress")
    conn = connect_readonly(warehouse_db)
    try:
        progress = poll_run_progress(conn, run_id)
        dash_components.render_run_progress(progress)
        if progress.status == "running":
            time.sleep(1.0)
            st.rerun()
        return progress.status
    finally:
        conn.close()
