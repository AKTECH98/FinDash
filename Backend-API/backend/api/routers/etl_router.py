"""
etl_router.py — Last ingestion run status.
GET /api/etl/status — Last successful ingestion timestamp
"""

import sqlite3
from fastapi import APIRouter, Depends
from backend.api.db import get_db

router = APIRouter(prefix="/api/etl", tags=["ETL"])


@router.get("/status")
def get_etl_status(db: sqlite3.Connection = Depends(get_db)):
    """Return the last successful ingestion run timestamp."""
    try:
        row = db.execute(
            """
            SELECT finished_at AS completed_at, status
            FROM ingestion_runs
            WHERE status = 'success' AND finished_at IS NOT NULL
            ORDER BY finished_at DESC
            LIMIT 1
            """
        ).fetchone()
        if not row:
            return {"status": "never_run", "message": "No ingestion runs recorded."}
        return dict(row)
    except Exception as exc:
        return {"status": "error", "message": str(exc)}
