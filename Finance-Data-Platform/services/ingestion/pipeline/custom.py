"""Custom file selection ingestion."""

from __future__ import annotations

import sqlite3

from services.ingestion.catalog.reports import ReportCandidate, candidate_chronological_key, fetch_candidates_by_message_ids
from services.ingestion.config import (
    CAMS_AUM_REPORTS,
    CAMS_INVESTOR_REPORTS,
    CAMS_TRANSACTION_REPORTS,
    KF_AUM_REPORTS,
    KF_INVESTOR_REPORTS_STAGE2,
    KF_INVESTOR_REPORTS_STAGE3,
    KF_TRANSACTION_REPORTS_STAGE2,
    KF_TRANSACTION_REPORTS_STAGE3,
    REGISTRAR_CAMS,
    REGISTRAR_KFINTECH,
)
from services.ingestion.logging.run_logger import RunLogger
from services.ingestion.pipeline.config import OrchestratorConfig, RunSummary
from services.ingestion.pipeline.load_reports import (
    load_aum_report,
    load_investor_report,
    load_transaction_report,
)

CAMS_REPORTS = frozenset({"WBR2", "WBR9", "WBR22", "WBR39"})
KF_REPORTS = frozenset({"MFSD201", "MFSD203", "MFSD211", "MFSD307", "MFSD310", "MFSD311"})
INVESTOR_REPORTS = frozenset(
    CAMS_INVESTOR_REPORTS
    + KF_INVESTOR_REPORTS_STAGE2
    + KF_INVESTOR_REPORTS_STAGE3
)
TRANSACTION_REPORTS = frozenset(
    CAMS_TRANSACTION_REPORTS
    + KF_TRANSACTION_REPORTS_STAGE2
    + KF_TRANSACTION_REPORTS_STAGE3
)
AUM_REPORTS = frozenset(CAMS_AUM_REPORTS + KF_AUM_REPORTS)


def registrar_for_report(report_no: str) -> str | None:
    if report_no in CAMS_REPORTS:
        return REGISTRAR_CAMS
    if report_no in KF_REPORTS:
        return REGISTRAR_KFINTECH
    return None


def run_custom_ingestion(
    conn: sqlite3.Connection,
    config: OrchestratorConfig,
    logger: RunLogger,
    summary: RunSummary,
) -> None:
    if not config.message_ids:
        return

    candidates = fetch_candidates_by_message_ids(
        config.reports_db,
        tuple(sorted(config.message_ids)),
        warehouse_conn=conn,
    )
    if not candidates:
        logger.warn("Custom ingestion: no matching files found")
        return

    broker_filter = config.effective_brokers()
    if broker_filter:
        candidates = [c for c in candidates if c.broker_code in broker_filter]

    candidates.sort(key=candidate_chronological_key)

    logger.info(
        "Custom ingestion starting",
        file_count=len(candidates),
    )

    for candidate in candidates:
        _load_candidate(conn, config, logger, summary, candidate)


def _load_candidate(
    conn: sqlite3.Connection,
    config: OrchestratorConfig,
    logger: RunLogger,
    summary: RunSummary,
    candidate: ReportCandidate,
) -> None:
    registrar = registrar_for_report(candidate.report_no)
    if registrar is None:
        logger.warn(
            f"Skipping unknown report type {candidate.report_no}",
            message_id=candidate.message_id,
        )
        return

    if candidate.report_no in INVESTOR_REPORTS:
        load_investor_report(conn, config, logger, candidate, registrar, 2, summary)
    elif candidate.report_no in TRANSACTION_REPORTS:
        load_transaction_report(conn, config, logger, candidate, registrar, 2, summary)
    elif candidate.report_no in AUM_REPORTS:
        load_aum_report(conn, config, logger, candidate, registrar, 2, summary)
    else:
        logger.warn(
            f"Skipping unsupported report {candidate.report_no} for custom load",
            message_id=candidate.message_id,
        )

    broker_key = f"{registrar}/{candidate.broker_code}"
    if broker_key not in summary.brokers_processed:
        summary.brokers_processed.append(broker_key)
