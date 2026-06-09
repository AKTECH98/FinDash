"""Report file filters and preview for the Run page."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from apps.streamlit.shared.db import db_exists
from apps.streamlit.warehouse_ingestion_dashboard.queries import (
    fetch_broker_options,
    fetch_report_files,
)
from services.ingestion.catalog.reports import ReportFileRow
from services.ingestion.config import EXCLUDED_REPORT_TYPES, WAREHOUSE_REPORT_TYPES


def render_report_filters(
    reports_db: Path,
    warehouse_db: Path,
) -> tuple[list[str], list[str], list[ReportFileRow], list[str]]:
    st.markdown("**Report files**")

    if not db_exists(reports_db):
        st.warning("Reports DB not found.")
        return [], [], [], []

    broker_options = fetch_broker_options(reports_db)

    filter_col1, filter_col2 = st.columns(2)
    with filter_col1:
        selected_brokers = st.multiselect(
            "Filter by broker",
            broker_options,
            key="run_filter_brokers",
        )
    with filter_col2:
        selected_reports = st.multiselect(
            "Filter by report type",
            list(WAREHOUSE_REPORT_TYPES),
            key="run_filter_report_types",
        )

    broker_filter = tuple(selected_brokers) if selected_brokers else None
    report_filter = tuple(selected_reports) if selected_reports else tuple(WAREHOUSE_REPORT_TYPES)

    files = fetch_report_files(
        reports_db,
        warehouse_db,
        broker_codes=broker_filter,
        report_nos=report_filter,
        include_ingested=True,
    )
    files = [f for f in files if f.report_no not in EXCLUDED_REPORT_TYPES]

    if not files:
        st.info("No report files match the current filters.")
        return selected_brokers, selected_reports, [], []

    df = pd.DataFrame(
        [
            {
                "select": False,
                "ingested": "yes" if f.ingested else "no",
                "report_no": f.report_no,
                "broker_code": f.broker_code,
                "from_date": f.from_date,
                "to_date": f.to_date,
                "filename": f.filename or f.local_path.split("/")[-1],
                "message_id": f.message_id,
            }
            for f in files
        ]
    )

    edited = st.data_editor(
        df,
        column_config={
            "select": st.column_config.CheckboxColumn("Select"),
            "message_id": st.column_config.TextColumn("Message ID", width="medium"),
        },
        disabled=["ingested", "report_no", "broker_code", "from_date", "to_date", "filename", "message_id"],
        hide_index=True,
        use_container_width=True,
        key="run_file_selection_editor",
    )

    selected_ids = edited.loc[edited["select"], "message_id"].tolist()
    already_ingested = edited.loc[
        edited["select"] & (edited["ingested"] == "yes"), "message_id"
    ].tolist()

    gap_count = sum(1 for f in files if not f.ingested)
    selection_note = f" · {len(selected_ids)} selected" if selected_ids else ""
    st.caption(f"{len(files)} file(s) matching filters · {gap_count} not ingested{selection_note}")

    if already_ingested:
        st.warning(
            f"{len(already_ingested)} selected file(s) are already ingested and will be skipped."
        )

    return selected_brokers, selected_reports, files, selected_ids
