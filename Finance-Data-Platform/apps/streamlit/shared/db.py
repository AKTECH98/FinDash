"""Shared Streamlit database helpers."""

from __future__ import annotations

import sqlite3
from pathlib import Path


def connect_readonly(db_path: Path) -> sqlite3.Connection:
    path = Path(db_path).resolve()
    uri = f"file:{path}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def connect_readwrite(db_path: Path) -> sqlite3.Connection:
    path = Path(db_path).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def db_exists(db_path: Path) -> bool:
    return Path(db_path).is_file()


def ensure_warehouse_db(db_path: Path) -> Path:
    """Create warehouse DB file and apply schema when missing or uninitialized."""
    from services.ingestion.warehouse.connection import connect, ensure_schema

    path = Path(db_path)
    conn = connect(path)
    try:
        ensure_schema(conn)
    finally:
        conn.close()
    return path
