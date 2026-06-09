"""Stage 2: new broker onboarding."""

from __future__ import annotations

import sqlite3

from services.ingestion.catalog.reports import select_longest_duration_with_skips
from services.ingestion.config import (
    CAMS_INVESTOR_REPORTS,
    CAMS_TRANSACTION_REPORTS,
    KF_INVESTOR_REPORTS_STAGE2,
    KF_TRANSACTION_REPORTS_STAGE2,
    REGISTRAR_CAMS,
)
from services.ingestion.logging.run_logger import RunLogger
from services.ingestion.pipeline.broker_state import ensure_broker, update_sync_state
from services.ingestion.pipeline.config import OrchestratorConfig, RunSummary
from services.ingestion.pipeline.load_reports import load_investor_report, load_transaction_report
from services.ingestion.pipeline.selection_log import log_overlap_skips, log_selected_candidate


def run_stage2_broker(
    conn: sqlite3.Connection,
    config: OrchestratorConfig,
    logger: RunLogger,
    registrar: str,
    broker_code: str,
    summary: RunSummary,
) -> None:
    ensure_broker(conn, registrar, broker_code)

    if registrar == REGISTRAR_CAMS:
        inv_reports = CAMS_INVESTOR_REPORTS
        txn_reports = CAMS_TRANSACTION_REPORTS
        inv_prefer = None
    else:
        inv_reports = KF_INVESTOR_REPORTS_STAGE2
        txn_reports = KF_TRANSACTION_REPORTS_STAGE2
        inv_prefer = "MFSD311"

    inv_result = select_longest_duration_with_skips(
        config.reports_db,
        broker_code,
        inv_reports,
        warehouse_conn=conn,
        prefer_report_no=inv_prefer,
    )
    txn_result = select_longest_duration_with_skips(
        config.reports_db,
        broker_code,
        txn_reports,
        warehouse_conn=conn,
    )

    log_overlap_skips(logger, inv_result.skipped)
    log_overlap_skips(logger, txn_result.skipped)

    inv_candidates = list(inv_result.selected)
    txn_candidates = list(txn_result.selected)

    if not inv_candidates and not txn_candidates:
        logger.warn(f"Stage 2: no reports found for {registrar}/{broker_code}")
        return

    for candidate in inv_candidates:
        log_selected_candidate(logger, stage=2, report_family="investor", candidate=candidate)
        load_investor_report(conn, config, logger, candidate, registrar, 2, summary)
    for candidate in txn_candidates:
        log_selected_candidate(logger, stage=2, report_family="transaction", candidate=candidate)
        load_transaction_report(conn, config, logger, candidate, registrar, 2, summary)

    update_sync_state(conn, registrar, broker_code, stage2_completed=True)
    summary.brokers_processed.append(f"{registrar}/{broker_code}")
