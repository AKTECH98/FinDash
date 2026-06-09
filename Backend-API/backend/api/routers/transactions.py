"""
transactions.py — Transaction statement endpoints.
GET /api/transactions — Paginated filtered transaction history
"""

import sqlite3
from fastapi import APIRouter, Depends, Query
from backend.api.db import get_db
from backend.api.filters import arn_filter

router = APIRouter(prefix="/api/transactions", tags=["Transactions"])


@router.get("")
def get_transactions(
    registrar:  str = Query(default="ALL"),
    arn:        str = Query(default="ALL"),
    client:     str = Query(default=""),
    scheme:     str = Query(default=""),
    trxn_type:  str = Query(default=""),        # Purchase | Redemption | SIP | Switch
    date_from:  str = Query(default=""),
    date_to:    str = Query(default=""),
    amc:        str = Query(default=""),
    page:       int = Query(default=1, ge=1),
    limit:      int = Query(default=50, ge=1, le=500),
    db: sqlite3.Connection = Depends(get_db),
):
    filters, params = [], []

    if registrar != "ALL":
        filters.append("registrar = ?"); params.append(registrar)
    arn_clause, arn_params = arn_filter(arn, "broker_code")
    if arn_clause:
        filters.append("broker_code = ?"); params.extend(arn_params)
    if client:
        filters.append("investor_name LIKE ?"); params.append(f"%{client}%")
    if scheme:
        filters.append("scheme_name LIKE ?"); params.append(f"%{scheme}%")
    if trxn_type:
        filters.append("trxn_type = ?"); params.append(trxn_type)
    if date_from:
        filters.append("trade_date >= ?"); params.append(date_from)
    if date_to:
        filters.append("trade_date <= ?"); params.append(date_to)
    if amc:
        filters.append("amc_code = ?"); params.append(amc)

    where  = ("WHERE " + " AND ".join(filters)) if filters else ""
    offset = (page - 1) * limit

    rows = db.execute(f"""
        SELECT
            id, registrar, folio_no, pan, investor_name,
            scheme_name, amc_code, broker_code,
            trxn_type, trxn_type_raw,
            trade_date, post_date,
            ROUND(units, 4) AS units,
            ROUND(nav, 4)   AS nav,
            ROUND(amount, 2) AS amount,
            trxn_no, remarks, stamp_duty, location
        FROM transactions
        {where}
        ORDER BY trade_date DESC, id DESC
        LIMIT ? OFFSET ?
    """, params + [limit, offset]).fetchall()

    total = db.execute(f"SELECT COUNT(*) FROM transactions {where}", params).fetchone()[0]

    # Summary stats for the current filter
    summary = db.execute(f"""
        SELECT
            trxn_type,
            COUNT(*) AS count,
            ROUND(SUM(amount), 2) AS total_amount
        FROM transactions {where}
        GROUP BY trxn_type
        ORDER BY total_amount DESC
    """, params).fetchall()

    return {
        "page": page, "limit": limit, "total": total,
        "data": [dict(r) for r in rows],
        "summary_by_type": [dict(r) for r in summary],
    }


@router.get("/types")
def get_transaction_types(db: sqlite3.Connection = Depends(get_db)):
    rows = db.execute("SELECT DISTINCT trxn_type FROM transactions ORDER BY trxn_type").fetchall()
    return {"types": [r["trxn_type"] for r in rows]}
