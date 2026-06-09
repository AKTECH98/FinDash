#!/usr/bin/env python3
"""Apply warehouse schema type migrations to an existing warehouse.db."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from services.ingestion.config import DEFAULT_WAREHOUSE_DB
from services.ingestion.warehouse.connection import connect, ensure_schema


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--db",
        type=Path,
        default=DEFAULT_WAREHOUSE_DB,
        help=f"Warehouse SQLite path (default: {DEFAULT_WAREHOUSE_DB})",
    )
    args = parser.parse_args()

    conn = connect(args.db)
    try:
        ensure_schema(conn)
    finally:
        conn.close()

    version = connect(args.db).execute("PRAGMA user_version").fetchone()[0]
    print(f"Migrated {args.db} (schema user_version={version})")


if __name__ == "__main__":
    main()
