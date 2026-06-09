#!/usr/bin/env python3
"""Migrate reports.db from mailback_* mirror tables to Phase 3 pipeline junction tables."""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from services.mailback.config import DB_PATH
from services.mailback.storage.report_database import ReportDB, apply_reports_migrations, ensure_reports_schema


def migrate_reports_db_phase3(
    *,
    db_path: str | Path,
    dry_run: bool = False,
    backup: bool = True,
) -> dict[str, object]:
    path = Path(db_path).resolve()
    if not path.is_file():
        return {"status": "missing", "path": str(path)}

    if dry_run:
        import sqlite3

        conn = sqlite3.connect(path)
        try:
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
        finally:
            conn.close()
        legacy = [t for t in ("mailback_runs", "mailback_emails", "mailback_files") if t in tables]
        phase3 = [t for t in ("pipeline_runs", "run_messages", "run_files") if t in tables]
        return {
            "status": "dry_run",
            "path": str(path),
            "legacy_tables": legacy,
            "phase3_tables": phase3,
            "would_migrate": bool(legacy),
        }

    if backup:
        backup_path = path.with_suffix(path.suffix + ".pre-phase3.bak")
        shutil.copy2(path, backup_path)

    ensure_reports_schema(path)
    with ReportDB(str(path)) as db:
        apply_reports_migrations(db._conn)

    import sqlite3

    conn = sqlite3.connect(path)
    try:
        tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        run_count = conn.execute("SELECT COUNT(*) FROM pipeline_runs").fetchone()[0]
        msg_count = conn.execute("SELECT COUNT(*) FROM run_messages").fetchone()[0]
        file_count = conn.execute("SELECT COUNT(*) FROM run_files").fetchone()[0]
    finally:
        conn.close()

    return {
        "status": "applied",
        "path": str(path),
        "tables": sorted(tables),
        "pipeline_runs": run_count,
        "run_messages": msg_count,
        "run_files": file_count,
        "legacy_removed": not any(
            t in tables for t in ("mailback_runs", "mailback_emails", "mailback_files")
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Migrate reports.db to Phase 3 (pipeline_runs / run_messages / run_files)",
    )
    parser.add_argument(
        "--db-path",
        default=DB_PATH,
        help=f"Path to reports.db (default: {DB_PATH})",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Report legacy tables without writing",
    )
    parser.add_argument(
        "--no-backup",
        action="store_true",
        help="Skip creating a .pre-phase3.bak copy before migration",
    )
    args = parser.parse_args()

    summary = migrate_reports_db_phase3(
        db_path=args.db_path,
        dry_run=args.dry_run,
        backup=not args.no_backup,
    )
    print(summary)
    return 0 if summary.get("status") in ("applied", "dry_run", "missing") else 1


if __name__ == "__main__":
    raise SystemExit(main())
