#!/usr/bin/env python3
"""Backfill Gmail verification metadata on existing reports.db rows.

Uses config/tokens/gmail.json directly (ignores S3_BUCKET_NAME).
"""

from __future__ import annotations

import argparse
import logging
import sqlite3
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from services.mailback.config import DB_PATH, DOWNLOAD_DIR
from services.mailback.gmail import GmailClient
from services.mailback.gmail.auth import authenticate_local
from services.mailback.gmail.message_meta import (
    gmail_verification_fields,
    message_to_addresses,
)
from services.mailback.storage.report_database import ReportDB, ensure_reports_schema

logger = logging.getLogger(__name__)


def _rows_needing_backfill(
    conn: sqlite3.Connection,
    *,
    limit: int | None,
) -> list[str]:
    sql = """
        SELECT message_id
        FROM reports
        WHERE deleted = 0
          AND (
            gmail_thread_id IS NULL OR TRIM(gmail_thread_id) = ''
            OR gmail_sender IS NULL OR TRIM(gmail_sender) = ''
            OR gmail_to IS NULL OR TRIM(gmail_to) = ''
            OR snippet IS NULL OR TRIM(snippet) = ''
            OR rfc822_message_id IS NULL OR TRIM(rfc822_message_id) = ''
            OR gmail_message_id IS NULL OR TRIM(gmail_message_id) = ''
          )
        ORDER BY mail_received_at DESC, message_id ASC
    """
    params: list[object] = []
    if limit is not None:
        sql += " LIMIT ?"
        params.append(int(limit))
    rows = conn.execute(sql, params).fetchall()
    return [str(row[0]) for row in rows if row[0]]


def backfill_gmail_preview_metadata(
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
        return {"candidates": 0, "updated": 0, "failed": 0}

    if dry_run:
        logger.info("Dry run: would update %s row(s)", len(message_ids))
        return {"candidates": len(message_ids), "updated": 0, "failed": 0}

    client = GmailClient(authenticate_local(), DOWNLOAD_DIR)
    updated = 0
    failed = 0

    with ReportDB(path) as db:
        for message_id in message_ids:
            try:
                msg = client.fetch_message(message_id)
                verification = gmail_verification_fields(msg)
                db.ensure_message(
                    message_id,
                    "",
                    mail_received_at=None,
                    gmail_message_id=verification["gmail_message_id"] or message_id,
                    gmail_thread_id=verification["gmail_thread_id"] or None,
                    rfc822_message_id=verification["rfc822_message_id"] or None,
                    gmail_sender=verification["sender"] or None,
                    gmail_to=message_to_addresses(msg) or None,
                    snippet=verification["snippet"] or None,
                )
                updated += 1
            except Exception:
                logger.exception("Failed to backfill message_id=%s", message_id)
                failed += 1

    return {
        "candidates": len(message_ids),
        "updated": updated,
        "failed": failed,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Backfill Gmail thread/sender/to/snippet metadata in reports.db",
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
    summary = backfill_gmail_preview_metadata(
        db_path=args.db_path,
        dry_run=args.dry_run,
        limit=args.limit,
    )
    logger.info(
        "Backfill complete: candidates=%s updated=%s failed=%s",
        summary["candidates"],
        summary["updated"],
        summary["failed"],
    )
    return 1 if summary["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
