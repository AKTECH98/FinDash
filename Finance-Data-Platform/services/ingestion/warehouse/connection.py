"""Warehouse SQLite connection and schema bootstrap."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from services.ingestion.config import SCHEMA_FILES
from services.ingestion.warehouse.schema_migrations import run_warehouse_schema_migrations


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def connect(db_path: Path | str) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.row_factory = sqlite3.Row
    return conn


def ensure_schema(conn: sqlite3.Connection, schema_files: tuple[Path, ...] = SCHEMA_FILES) -> None:
    for schema_path in schema_files:
        sql = schema_path.read_text(encoding="utf-8")
        conn.executescript(sql)
    _migrate_broker_sync_state(conn)
    run_warehouse_schema_migrations(conn)
    conn.commit()


def _migrate_broker_sync_state(conn: sqlite3.Connection) -> None:
    """Add columns to existing broker_sync_state tables idempotently."""
    existing = {row[1] for row in conn.execute("PRAGMA table_info(broker_sync_state)").fetchall()}
    if "aum_last_to_date" not in existing:
        conn.execute("ALTER TABLE broker_sync_state ADD COLUMN aum_last_to_date TEXT")
    if "aum_last_message_id" not in existing:
        conn.execute("ALTER TABLE broker_sync_state ADD COLUMN aum_last_message_id TEXT")
