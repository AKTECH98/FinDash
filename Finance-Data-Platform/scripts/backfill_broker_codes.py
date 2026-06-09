#!/usr/bin/env python3
"""Backfill broker_code on report_metadata from extracted report files."""

from __future__ import annotations

import argparse
import logging
import sqlite3
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from services.mailback.config import DB_PATH
from services.mailback.storage import status as dl_status
from services.mailback.storage.broker_code_extract import extract_broker_code_from_paths
from services.mailback.storage.report_database import ReportDB, ensure_reports_schema

logger = logging.getLogger(__name__)


def _rows_needing_backfill(
    conn: sqlite3.Connection,
    *,
    limit: int | None,
    refresh_invalid: bool = True,
) -> list[str]:
    invalid_clause = ""
    if refresh_invalid:
        invalid_clause = """
          OR (
            rm.broker_code IS NOT NULL
            AND TRIM(rm.broker_code) != ''
            AND UPPER(TRIM(rm.broker_code)) NOT LIKE 'ARN-%'
          )
        """
    sql = f"""
        SELECT DISTINCT m.message_id
        FROM messages m
        JOIN report_metadata rm ON rm.message_id = m.message_id
        JOIN message_files mf ON mf.message_id = m.message_id
        WHERE m.deleted = 0
          AND m.download_status = ?
          AND mf.file_role = 'extracted'
          AND (
            rm.broker_code IS NULL
            OR TRIM(rm.broker_code) = ''
            {invalid_clause}
          )
        ORDER BY m.mail_received_at DESC, m.message_id ASC
    """
    params: list[object] = [dl_status.EXTRACTED]
    if limit is not None:
        sql += " LIMIT ?"
        params.append(int(limit))
    rows = conn.execute(sql, params).fetchall()
    return [str(row[0]) for row in rows if row[0]]


def backfill_broker_codes(
    *,
    db_path: str | Path | None = None,
    dry_run: bool = False,
    limit: int | None = None,
) -> dict[str, int]:
    path = str(db_path or DB_PATH)
    ensure_reports_schema(path)

    conn = sqlite3.connect(path, check_same_thread=False)
    try:
        message_ids = _rows_needing_backfill(conn, limit=limit)
    finally:
        conn.close()

    if not message_ids:
        return {"candidates": 0, "updated": 0, "failed": 0, "skipped": 0}

    if dry_run:
        logger.info("Dry run: would update %s row(s)", len(message_ids))
        return {
            "candidates": len(message_ids),
            "updated": 0,
            "failed": 0,
            "skipped": 0,
        }

    updated = 0
    failed = 0
    skipped = 0

    with ReportDB(path) as db:
        for message_id in message_ids:
            try:
                paths = db.list_extracted_paths_for_message(message_id)
                report_no = db.get_report_no(message_id)
                broker_code = extract_broker_code_from_paths(
                    paths,
                    report_no_hint=report_no,
                )
                if not broker_code:
                    skipped += 1
                    continue
                db.set_broker_code(message_id, broker_code)
                updated += 1
            except Exception:
                logger.exception("Failed to backfill broker_code for message_id=%s", message_id)
                failed += 1

    return {
        "candidates": len(message_ids),
        "updated": updated,
        "failed": failed,
        "skipped": skipped,
    }


def _checkpoint_wal(db_path: str) -> None:
    """Merge WAL pages into the main DB file (helps external SQLite viewers)."""
    conn = sqlite3.connect(db_path, check_same_thread=False)
    try:
        conn.execute("PRAGMA wal_checkpoint(FULL)")
        conn.commit()
    finally:
        conn.close()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Backfill broker_code from extracted CAMS/KFintech report files",
    )
    parser.add_argument(
        "--db-path",
        default=DB_PATH,
        help=f"Path to reports.db (default: {DB_PATH})",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Report how many rows would be updated without writing",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum number of rows to process",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if not args.dry_run:
        logger.warning(
            "Back up reports.db before running (e.g. cp %s %s.bak)",
            args.db_path,
            args.db_path,
        )

    summary = backfill_broker_codes(
        db_path=args.db_path,
        dry_run=args.dry_run,
        limit=args.limit,
    )
    if not args.dry_run and summary["updated"]:
        _checkpoint_wal(str(args.db_path))
    logger.info(
        "Backfill complete: candidates=%s updated=%s skipped=%s failed=%s",
        summary["candidates"],
        summary["updated"],
        summary["skipped"],
        summary["failed"],
    )
    return 1 if summary["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
