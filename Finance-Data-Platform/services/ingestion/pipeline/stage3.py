"""Stage 3: incremental broker updates."""

from __future__ import annotations

import sqlite3

from services.ingestion.catalog.reports import (
    select_incremental_aum_with_skips,
    select_incremental_with_skips,
)
from services.ingestion.config import (
    CAMS_AUM_REPORTS,
    CAMS_INVESTOR_REPORTS,
    CAMS_TRANSACTION_REPORTS,
    KF_AUM_REPORTS,
    KF_INVESTOR_REPORTS_STAGE3,
    KF_TRANSACTION_REPORTS_STAGE3,
    REGISTRAR_CAMS,
)
from services.ingestion.logging.run_logger import RunLogger
from services.ingestion.pipeline.broker_state import ensure_broker, get_sync_state
from services.ingestion.pipeline.config import OrchestratorConfig, RunSummary
from services.ingestion.pipeline.load_reports import (
    load_aum_report,
    load_investor_report,
    load_transaction_report,
)
from services.ingestion.pipeline.selection_log import log_overlap_skips, log_selected_candidate


def run_stage3_broker(
    conn: sqlite3.Connection,
    config: OrchestratorConfig,
    logger: RunLogger,
    registrar: str,
    broker_code: str,
    summary: RunSummary,
) -> None:
    ensure_broker(conn, registrar, broker_code)
    state = get_sync_state(conn, registrar, broker_code)

    if registrar == REGISTRAR_CAMS:
        inv_reports = CAMS_INVESTOR_REPORTS
        txn_reports = CAMS_TRANSACTION_REPORTS
        aum_reports = CAMS_AUM_REPORTS
    else:
        inv_reports = KF_INVESTOR_REPORTS_STAGE3
        txn_reports = KF_TRANSACTION_REPORTS_STAGE3
        aum_reports = KF_AUM_REPORTS

    inv_result = select_incremental_with_skips(
        config.reports_db,
        broker_code,
        inv_reports,
        state["investor_last_to_date"],
        warehouse_conn=conn,
    )
    txn_result = select_incremental_with_skips(
        config.reports_db,
        broker_code,
        txn_reports,
        state["transaction_last_to_date"],
        warehouse_conn=conn,
    )
    aum_result = select_incremental_aum_with_skips(
        config.reports_db,
        broker_code,
        aum_reports,
        state["aum_last_to_date"],
        warehouse_conn=conn,
    )

    log_overlap_skips(logger, inv_result.skipped)
    log_overlap_skips(logger, txn_result.skipped)
    log_overlap_skips(logger, aum_result.skipped)

    inv_candidates = list(inv_result.selected)
    txn_candidates = list(txn_result.selected)
    aum_candidates = list(aum_result.selected)

    for candidate in inv_candidates:
        log_selected_candidate(logger, stage=3, report_family="investor", candidate=candidate)
    for candidate in txn_candidates:
        log_selected_candidate(logger, stage=3, report_family="transaction", candidate=candidate)
    for candidate in aum_candidates:
        log_selected_candidate(logger, stage=3, report_family="aum", candidate=candidate)

    if not inv_candidates and not txn_candidates and not aum_candidates:
        logger.info(f"Stage 3: no new reports for {registrar}/{broker_code}")
        return

    for candidate in inv_candidates:
        load_investor_report(conn, config, logger, candidate, registrar, 3, summary)
    for candidate in txn_candidates:
        load_transaction_report(conn, config, logger, candidate, registrar, 3, summary)
    for candidate in aum_candidates:
        load_aum_report(conn, config, logger, candidate, registrar, 3, summary)

    summary.brokers_processed.append(f"{registrar}/{broker_code}")
