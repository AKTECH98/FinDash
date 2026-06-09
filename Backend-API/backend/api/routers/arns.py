"""
arns.py — Distinct broker ARN codes for the global selector.
GET /api/arns
"""

import sqlite3
from fastapi import APIRouter, Depends
from backend.api.db import get_db
from backend.broker_code import is_valid_broker_code, sql_valid_broker_clause

router = APIRouter(prefix="/api/arns", tags=["ARNs"])


@router.get("")
def list_arns(db: sqlite3.Connection = Depends(get_db)):
    valid = sql_valid_broker_clause("broker_code")
    rows = db.execute(
        f"""
        SELECT DISTINCT broker_code AS arn
        FROM (
            SELECT broker_code FROM portfolios WHERE {valid}
            UNION
            SELECT broker_code FROM transactions WHERE {valid}
        )
        ORDER BY arn
        """
    ).fetchall()
    arns = [r["arn"] for r in rows if is_valid_broker_code(r["arn"])]
    return {"arns": arns}
