"""Broker Coverage page."""

from __future__ import annotations

import streamlit as st

from apps.streamlit.shared.db import ensure_warehouse_db
from apps.streamlit.warehouse_ingestion_dashboard import components as dash_components
from apps.streamlit.warehouse_ingestion_dashboard.queries import (
    BrokerCoverageAnalysis,
    analyze_broker_coverage,
    default_paths,
    fetch_broker_list_for_coverage,
    fetch_uningested_catalog_files,
)
from services.ingestion.config import AUM_REPORTS, TRANSACTION_REPORTS


def _render_family_tab(
    reports_db,
    warehouse_db,
    broker_code: str,
    analysis: BrokerCoverageAnalysis,
    *,
    family_label: str,
    report_nos: tuple[str, ...],
    tab_key: str,
) -> None:
    with st.expander("How to read this chart"):
        st.markdown(
            "Blue = ingested date ranges. Orange = catalog files available but not ingested. "
            "Red dashed = missing coverage gaps. Investor/client reports are excluded."
        )
        st.caption(
            "Gap severity: Small (1–7 days), Medium (8–30), Large (31–179), Critical (180+)."
        )

    dash_components.render_broker_coverage_chart(family_label, list(analysis.segments), list(analysis.gaps))

    dash_components.render_coverage_gaps_table(analysis.gaps, key_prefix=tab_key)

    uningested_files = fetch_uningested_catalog_files(
        reports_db,
        warehouse_db,
        broker_code,
        report_nos,
    )
    dash_components.render_uningested_files_table(uningested_files)


def render() -> None:
    st.subheader("Broker Coverage")
    st.caption("Inspect one broker at a time. Use gap severity to prioritize missing coverage.")

    paths = default_paths()
    warehouse_db = ensure_warehouse_db(paths["warehouse_db"])
    reports_db = paths["reports_db"]

    if not reports_db.is_file():
        st.warning(f"Reports DB not found: `{reports_db}`")
        return

    brokers = fetch_broker_list_for_coverage(reports_db, warehouse_db)
    if not brokers:
        st.info("No transaction or AUM report files found for any broker.")
        return

    broker_code = st.selectbox("Broker", brokers, key="broker_coverage_broker")

    txn_analysis = analyze_broker_coverage(
        reports_db,
        warehouse_db,
        broker_code,
        TRANSACTION_REPORTS,
    )
    aum_analysis = analyze_broker_coverage(
        reports_db,
        warehouse_db,
        broker_code,
        AUM_REPORTS,
    )

    st.markdown('<div class="kpi-row-spacer"></div>', unsafe_allow_html=True)
    dash_components.render_broker_coverage_summary(txn_analysis, aum_analysis)
    st.markdown('<div class="kpi-row-spacer"></div>', unsafe_allow_html=True)

    txn_tab, aum_tab = st.tabs(["Transactions", "AUM"])
    with txn_tab:
        _render_family_tab(
            reports_db,
            warehouse_db,
            broker_code,
            txn_analysis,
            family_label="Transactions",
            report_nos=TRANSACTION_REPORTS,
            tab_key="coverage_txn",
        )
    with aum_tab:
        _render_family_tab(
            reports_db,
            warehouse_db,
            broker_code,
            aum_analysis,
            family_label="AUM",
            report_nos=AUM_REPORTS,
            tab_key="coverage_aum",
        )
