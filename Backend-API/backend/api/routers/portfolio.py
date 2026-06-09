"""
portfolio.py — Portfolio holdings and unrealized gain endpoints.
GET /api/portfolio          — Holdings with unrealized gain
GET /api/portfolio/summary  — Aggregated by client or scheme
"""

import sqlite3
from fastapi import APIRouter, Depends, Query
from backend.api.db import get_db
from backend.api.filters import arn_filter

router = APIRouter(prefix="/api/portfolio", tags=["Portfolio"])


@router.get("")
def get_portfolio(
    registrar: str = Query(default="ALL"),
    arn:       str = Query(default="ALL"),
    client: str   = Query(default=""),
    scheme: str   = Query(default=""),
    amc:    str   = Query(default=""),
    page:   int   = Query(default=1, ge=1),
    limit:  int   = Query(default=50, ge=1, le=500),
    db: sqlite3.Connection = Depends(get_db),
):
    """
    Returns current holdings with unrealized gain/loss.
    Cost basis = sum of purchase amounts from transactions for that folio+scheme.
    Unrealized gain = current_value - cost_basis.
    """
    filters = []
    params  = []

    if registrar != "ALL":
        filters.append("p.registrar = ?")
        params.append(registrar)
    arn_clause, arn_params = arn_filter(arn, "p.broker_code")
    if arn_clause:
        filters.append("p.broker_code = ?")
        params.extend(arn_params)
    if client:
        filters.append("p.investor_name LIKE ?")
        params.append(f"%{client}%")
    if scheme:
        filters.append("p.scheme_name LIKE ?")
        params.append(f"%{scheme}%")
    if amc:
        filters.append("p.amc_code = ?")
        params.append(amc)

    where = ("WHERE " + " AND ".join(filters)) if filters else ""
    offset = (page - 1) * limit

    rows = db.execute(f"""
        WITH latest AS (
            SELECT folio_no, scheme_code, registrar, MAX(report_date) AS max_date
            FROM portfolios
            GROUP BY folio_no, scheme_code, registrar
        ),
        cost_basis AS (
            SELECT
                folio_no, scheme_code, registrar,
                COALESCE(SUM(CASE WHEN trxn_type IN ('Purchase','SIP','Reinvestment') THEN amount ELSE 0 END), 0) AS invested_amount,
                COALESCE(SUM(CASE WHEN trxn_type IN ('Redemption','Switch') THEN amount ELSE 0 END), 0)          AS redeemed_amount
            FROM transactions
            GROUP BY folio_no, scheme_code, registrar
        )
        SELECT
            p.registrar,
            p.folio_no,
            p.pan,
            p.investor_name,
            p.scheme_name,
            p.amc_code,
            p.broker_code,
            p.closing_units,
            p.current_value,
            p.nav,
            p.report_date,
            p.city,
            p.tax_status,
            COALESCE(c.invested_amount - c.redeemed_amount, 0)                         AS cost_basis,
            ROUND(p.current_value - COALESCE(c.invested_amount - c.redeemed_amount, 0), 2) AS unrealized_gain,
            CASE
                WHEN COALESCE(c.invested_amount - c.redeemed_amount, 0) > 0
                THEN ROUND(
                    (p.current_value - COALESCE(c.invested_amount - c.redeemed_amount, 0))
                    / COALESCE(c.invested_amount - c.redeemed_amount, 0) * 100, 2)
                ELSE NULL
            END AS gain_pct
        FROM portfolios p
        INNER JOIN latest l
            ON p.folio_no = l.folio_no
            AND p.scheme_code = l.scheme_code
            AND p.registrar = l.registrar
            AND p.report_date = l.max_date
        LEFT JOIN cost_basis c
            ON p.folio_no = c.folio_no
            AND p.scheme_code = c.scheme_code
            AND p.registrar = c.registrar
        {where}
        ORDER BY p.current_value DESC
        LIMIT ? OFFSET ?
    """, params + [limit, offset]).fetchall()

    total = db.execute(f"""
        WITH latest AS (
            SELECT folio_no, scheme_code, registrar, MAX(report_date) AS max_date
            FROM portfolios GROUP BY folio_no, scheme_code, registrar
        )
        SELECT COUNT(*)
        FROM portfolios p
        INNER JOIN latest l
            ON p.folio_no = l.folio_no AND p.scheme_code = l.scheme_code
            AND p.registrar = l.registrar AND p.report_date = l.max_date
        {where}
    """, params).fetchone()[0]

    return {
        "page": page, "limit": limit, "total": total,
        "data": [dict(r) for r in rows],
    }


@router.get("/summary")
def get_portfolio_summary(
    registrar: str = Query(default="ALL"),
    arn:       str = Query(default="ALL"),
    db: sqlite3.Connection = Depends(get_db),
):
    filters, params = [], []
    if registrar != "ALL":
        filters.append("p.registrar = ?")
        params.append(registrar)
    arn_clause, arn_params = arn_filter(arn, "p.broker_code")
    if arn_clause:
        filters.append("p.broker_code = ?")
        params.extend(arn_params)
    where = ("WHERE " + " AND ".join(filters)) if filters else ""

    rows = db.execute(f"""
        WITH latest AS (
            SELECT folio_no, scheme_code, registrar, MAX(report_date) AS max_date
            FROM portfolios
            GROUP BY folio_no, scheme_code, registrar
        )
        SELECT
            p.investor_name,
            p.pan,
            p.registrar,
            COUNT(DISTINCT p.scheme_name) AS scheme_count,
            ROUND(SUM(p.current_value), 2) AS total_value,
            MAX(p.report_date) AS as_of
        FROM portfolios p
        INNER JOIN latest l
            ON p.folio_no = l.folio_no
            AND p.scheme_code = l.scheme_code
            AND p.registrar = l.registrar
            AND p.report_date = l.max_date
        {where}
        GROUP BY p.investor_name, p.pan, p.registrar
        ORDER BY total_value DESC
    """, params).fetchall()
    return {"data": [dict(r) for r in rows]}
