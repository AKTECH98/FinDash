#!/usr/bin/env python3
"""Prune redundant Lambda pipeline runs with identical email fingerprints.

Dry-run by default; pass --apply to delete duplicate runs from reports.db.
Local pipeline runs are never pruned.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from services.mailback.config import DB_PATH
from services.mailback.storage.normalized_store import prune_redundant_lambda_runs
from services.mailback.storage.report_database import ReportDB, ensure_reports_schema


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Prune duplicate Lambda pipeline runs from reports.db"
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=Path(DB_PATH),
        help="Path to reports.db (default: config DB_PATH)",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Delete pruned runs (default is dry-run only)",
    )
    args = parser.parse_args()

    db_path = args.db.resolve()
    if not db_path.is_file():
        print(f"Database not found: {db_path}", file=sys.stderr)
        return 1

    ensure_reports_schema(db_path)
    dry_run = not args.apply

    with ReportDB(str(db_path)) as db:
        pruned = prune_redundant_lambda_runs(db._conn, dry_run=dry_run)

    mode = "Would prune" if dry_run else "Pruned"
    if not pruned:
        print(f"{mode} 0 redundant Lambda run(s).")
        return 0

    print(f"{mode} {len(pruned)} redundant Lambda run(s):")
    for run_id in pruned:
        print(f"  - {run_id}")
    if dry_run:
        print("\nRe-run with --apply to delete these runs.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
