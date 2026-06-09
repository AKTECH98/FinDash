"""Shared report file loading for stages 2 and 3."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from services.ingestion.catalog.reports import ReportCandidate
from services.ingestion.config import REGISTRAR_CAMS
from services.ingestion.loaders.cams.aum import load_wbr22_into_warehouse
from services.ingestion.loaders.cams.investor_master import load_wbr9_into_warehouse
from services.ingestion.loaders.cams.transactions import load_wbr2_into_warehouse
from services.ingestion.loaders.kfintech.aum import load_kfintech_aum_into_warehouse
from services.ingestion.loaders.kfintech.investor_master import load_kfintech_investor_into_warehouse
from services.ingestion.loaders.kfintech.transactions import load_kfintech_transactions_into_warehouse
from services.ingestion.logging.run_logger import FileLoadStats, RunLogger
from services.ingestion.pipeline.broker_state import is_already_ingested, update_sync_state
from services.ingestion.pipeline.config import OrchestratorConfig, RunSummary
from services.ingestion.utils.dates import report_date_to_iso


def resolve_file_path(downloads_root: Path, local_path: str) -> Path:
    return downloads_root / local_path


def load_investor_report(
    conn: sqlite3.Connection,
    config: OrchestratorConfig,
    logger: RunLogger,
    candidate: ReportCandidate,
    registrar: str,
    stage: int,
    summary: RunSummary,
) -> None:
    if is_already_ingested(conn, candidate.message_id):
        logger.info(
            f"Skipping already ingested {candidate.report_no}",
            message_id=candidate.message_id,
        )
        return

    file_path = resolve_file_path(config.downloads_root, candidate.local_path)
    if registrar == REGISTRAR_CAMS:
        result = load_wbr9_into_warehouse(
            conn,
            file_path,
            source_message_id=candidate.message_id,
            broker_code=candidate.broker_code,
            strict_fk=config.strict,
        )
    else:
        result = load_kfintech_investor_into_warehouse(
            conn,
            file_path,
            source_message_id=candidate.message_id,
            broker_code=candidate.broker_code,
            strict_fk=config.strict,
        )

    logger.record_file(
        FileLoadStats(
            message_id=candidate.message_id,
            report_no=candidate.report_no,
            broker_code=candidate.broker_code,
            registrar=registrar,
            local_path=candidate.local_path,
            from_date=candidate.from_date,
            to_date=candidate.to_date,
            rows_read=result.rows_read,
            rows_inserted=result.rows_inserted,
            rows_updated=result.rows_updated,
            rows_skipped=result.rows_skipped,
            errors=result.errors,
        )
    )
    logger.mark_ingested_file(
        message_id=candidate.message_id,
        registrar=registrar,
        broker_code=candidate.broker_code,
        report_no=candidate.report_no,
        stage=stage,
        local_path=candidate.local_path,
        from_date=candidate.from_date,
        to_date=candidate.to_date,
    )
    logger.add_conflicts(result.conflicts)
    summary.conflicts += result.conflicts

    update_sync_state(
        conn,
        registrar,
        candidate.broker_code,
        investor_to_date=report_date_to_iso(candidate.to_date),
        investor_message_id=candidate.message_id,
    )
    logger.info(
        f"Loaded investor report {candidate.report_no} for {candidate.broker_code}",
        inserted=result.rows_inserted,
        updated=result.rows_updated,
    )


def load_transaction_report(
    conn: sqlite3.Connection,
    config: OrchestratorConfig,
    logger: RunLogger,
    candidate: ReportCandidate,
    registrar: str,
    stage: int,
    summary: RunSummary,
) -> None:
    if is_already_ingested(conn, candidate.message_id):
        logger.info(
            f"Skipping already ingested {candidate.report_no}",
            message_id=candidate.message_id,
        )
        return

    file_path = resolve_file_path(config.downloads_root, candidate.local_path)
    if registrar == REGISTRAR_CAMS:
        result = load_wbr2_into_warehouse(
            conn,
            file_path,
            source_message_id=candidate.message_id,
            strict_fk=config.strict,
        )
    else:
        result = load_kfintech_transactions_into_warehouse(
            conn,
            file_path,
            source_message_id=candidate.message_id,
            strict_fk=config.strict,
        )

    logger.record_file(
        FileLoadStats(
            message_id=candidate.message_id,
            report_no=candidate.report_no,
            broker_code=candidate.broker_code,
            registrar=registrar,
            local_path=candidate.local_path,
            from_date=candidate.from_date,
            to_date=candidate.to_date,
            rows_read=result.rows_read,
            rows_inserted=result.rows_inserted,
            rows_updated=result.rows_updated,
            rows_skipped=result.rows_skipped,
            errors=result.errors,
        )
    )
    logger.mark_ingested_file(
        message_id=candidate.message_id,
        registrar=registrar,
        broker_code=candidate.broker_code,
        report_no=candidate.report_no,
        stage=stage,
        local_path=candidate.local_path,
        from_date=candidate.from_date,
        to_date=candidate.to_date,
    )
    update_sync_state(
        conn,
        registrar,
        candidate.broker_code,
        transaction_to_date=report_date_to_iso(candidate.to_date),
        transaction_message_id=candidate.message_id,
    )
    logger.info(
        f"Loaded transaction report {candidate.report_no} for {candidate.broker_code}",
        inserted=result.rows_inserted,
        updated=result.rows_updated,
    )


def _aum_watermark_date(candidate: ReportCandidate) -> str | None:
    iso = report_date_to_iso(candidate.to_date)
    if iso:
        return iso
    if candidate.mail_received_at:
        return candidate.mail_received_at[:10]
    return report_date_to_iso(candidate.from_date)


def load_aum_report(
    conn: sqlite3.Connection,
    config: OrchestratorConfig,
    logger: RunLogger,
    candidate: ReportCandidate,
    registrar: str,
    stage: int,
    summary: RunSummary,
) -> None:
    if is_already_ingested(conn, candidate.message_id):
        logger.info(
            f"Skipping already ingested {candidate.report_no}",
            message_id=candidate.message_id,
        )
        return

    file_path = resolve_file_path(config.downloads_root, candidate.local_path)
    if registrar == REGISTRAR_CAMS:
        result = load_wbr22_into_warehouse(
            conn,
            file_path,
            source_message_id=candidate.message_id,
            broker_code=candidate.broker_code,
            fallback_report_date=candidate.to_date or candidate.from_date,
            strict_fk=config.strict,
        )
    else:
        result = load_kfintech_aum_into_warehouse(
            conn,
            file_path,
            source_message_id=candidate.message_id,
            strict_fk=config.strict,
        )

    logger.record_file(
        FileLoadStats(
            message_id=candidate.message_id,
            report_no=candidate.report_no,
            broker_code=candidate.broker_code,
            registrar=registrar,
            local_path=candidate.local_path,
            from_date=candidate.from_date,
            to_date=candidate.to_date,
            rows_read=result.rows_read,
            rows_inserted=result.rows_inserted,
            rows_updated=result.rows_updated,
            rows_skipped=result.rows_skipped,
            errors=result.errors,
        )
    )
    logger.mark_ingested_file(
        message_id=candidate.message_id,
        registrar=registrar,
        broker_code=candidate.broker_code,
        report_no=candidate.report_no,
        stage=stage,
        local_path=candidate.local_path,
        from_date=candidate.from_date,
        to_date=candidate.to_date,
    )
    update_sync_state(
        conn,
        registrar,
        candidate.broker_code,
        aum_to_date=_aum_watermark_date(candidate),
        aum_message_id=candidate.message_id,
    )
    logger.info(
        f"Loaded AUM report {candidate.report_no} for {candidate.broker_code}",
        inserted=result.rows_inserted,
        updated=result.rows_updated,
    )
