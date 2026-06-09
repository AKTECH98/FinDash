"""
db.py — Read-only SQLite connection to the warehouse.
"""

import os
import sqlite3
from pathlib import Path
from typing import Generator

from backend.api.warehouse_compat import init_compat_views
from backend.paths import data_root

_DEFAULT_WAREHOUSE = data_root() / "ingestion" / "warehouse.db"
WAREHOUSE_DB = Path(os.environ.get("WAREHOUSE_DB_PATH", str(_DEFAULT_WAREHOUSE)))


def _open_connection(*, read_only: bool) -> sqlite3.Connection:
    if read_only:
        conn = sqlite3.connect(
            f"file:{WAREHOUSE_DB}?mode=ro",
            uri=True,
            check_same_thread=False,
        )
    else:
        conn = sqlite3.connect(str(WAREHOUSE_DB), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    init_compat_views(conn)
    return conn


def get_db() -> Generator[sqlite3.Connection, None, None]:
    """FastAPI dependency — yields a read-only warehouse connection."""
    conn = _open_connection(read_only=True)
    try:
        yield conn
    finally:
        conn.close()


def get_rw_db() -> Generator[sqlite3.Connection, None, None]:
    """Read-write connection (for status queries that need write-capable URI)."""
    conn = _open_connection(read_only=False)
    try:
        yield conn
    finally:
        conn.close()
