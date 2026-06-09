#!/usr/bin/env python3
"""Verify reports.db is on Phase 3 schema (reports is a VIEW, no mailback_* tables)."""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from services.mailback.config import DB_PATH
from services.mailback.storage.broker_code_registry import REPORT_BROKER_COLUMNS


def _sqlite_object_type(conn: sqlite3.Connection, name: str) -> str | None:
    row = conn.execute(
        "SELECT type FROM sqlite_master WHERE name = ?",
        (name,),
    ).fetchone()
    return row[0] if row else None


def _uncovered_report_nos(conn: sqlite3.Connection) -> list[str]:
    rows = conn.execute(
        """
        SELECT DISTINCT UPPER(TRIM(report_no))
        FROM report_metadata
        WHERE report_no IS NOT NULL AND TRIM(report_no) != ''
        """
    ).fetchall()
    seen = {str(row[0]) for row in rows if row[0]}
    return sorted(key for key in seen if key not in REPORT_BROKER_COLUMNS)


def verify_reports_db(db_path: str) -> int:
    """Return 0 if OK, 2 if monolithic reports TABLE needs one-time migrate."""
    path = Path(db_path)
    if not path.is_file():
        print(f"OK: no database at {path} (fresh install will use schema.sql)")
        return 0

    conn = sqlite3.connect(path)
    try:
        reports_type = _sqlite_object_type(conn, "reports")
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }

        if reports_type == "view":
            print(f"OK: reports is a VIEW at {path}")
            legacy = [t for t in ("mailback_runs", "mailback_emails", "mailback_files") if t in tables]
            if legacy:
                print(
                    f"WARN: legacy mirror tables still present: {', '.join(legacy)}. "
                    "Run scripts/migrate_reports_db_phase3.py --apply"
                )
                return 1
            phase3 = {"pipeline_runs", "run_messages", "run_files"}
            missing = sorted(phase3 - tables)
            if missing:
                print(f"WARN: Phase 3 tables missing: {', '.join(missing)}")
                return 1
            if "reports_legacy" in tables:
                count = conn.execute(
                    "SELECT COUNT(*) FROM reports_legacy"
                ).fetchone()[0]
                print(
                    f"WARN: reports_legacy still exists ({count} rows). "
                    "Re-open with ReportDB to drop automatically."
                )
            print("OK: Phase 3 pipeline tables present; no mailback_* mirror tables")
            if "report_metadata" in tables:
                meta_cols = {
                    row[1]
                    for row in conn.execute("PRAGMA table_info(report_metadata)")
                }
                if "broker_code" not in meta_cols:
                    print(
                        "WARN: report_metadata.broker_code missing; "
                        "re-open with ReportDB to apply migration."
                    )
                    return 1
                indexes = {
                    row[0]
                    for row in conn.execute(
                        "SELECT name FROM sqlite_master WHERE type = 'index'"
                    )
                }
                if "idx_report_metadata_broker_code" not in indexes:
                    print("WARN: idx_report_metadata_broker_code missing")
                    return 1
                uncovered = _uncovered_report_nos(conn)
                if uncovered:
                    print(
                        "WARN: report_no values in DB not in broker registry: "
                        + ", ".join(uncovered)
                    )
            return 0

        if reports_type == "table":
            print(
                f"ERROR: reports is still a TABLE at {path}. "
                "Restore from backup or recreate reports.db from "
                "databases/mailback/schema.sql (Phase 2 Full only)."
            )
            return 2

        if "messages" in tables:
            print(
                f"WARN: messages table exists but reports object missing at {path}. "
                "Re-open with ReportDB or apply schema."
            )
            return 1

        print(f"OK: empty or pre-initialization database at {path}")
        return 0
    finally:
        conn.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify mailback reports.db schema")
    parser.add_argument(
        "--db-path",
        default=DB_PATH,
        help=f"Path to reports.db (default: {DB_PATH})",
    )
    args = parser.parse_args()
    return verify_reports_db(args.db_path)


if __name__ == "__main__":
    raise SystemExit(main())
