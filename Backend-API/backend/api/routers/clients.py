"""
clients.py — Client master endpoints.
GET /api/clients            — List all clients
GET /api/clients/{pan}      — Single client profile with holdings
GET /api/clients/by-uid/{client_uid} — Profile by client_uid
"""

import sqlite3
from fastapi import APIRouter, Depends, Query, HTTPException
from backend.api.db import get_db
from backend.api.queries.portfolio_latest import (
    client_holdings_cte_sql,
    count_active_clients,
)

router = APIRouter(prefix="/api/clients", tags=["Clients"])


def _client_list_filters(
    registrar: str,
    arn: str,
    search: str,
    city: str,
) -> tuple[list[str], list]:
    filters, params = [], []
    if registrar != "ALL":
        filters.append("c.registrar = ?")
        params.append(registrar)
    if arn != "ALL":
        filters.append("""
            EXISTS (
                SELECT 1 FROM holdings_agg h
                WHERE h.client_uid = c.client_uid AND h.registrar = c.registrar
            )
        """)
    if search:
        filters.append(
            "(c.investor_name LIKE ? OR c.pan LIKE ? OR c.email LIKE ? OR c.client_uid LIKE ?)"
        )
        params.extend([f"%{search}%"] * 4)
    if city:
        filters.append("c.city LIKE ?")
        params.append(f"%{city}%")
    return filters, params


@router.get("")
def get_clients(
    registrar: str = Query(default="ALL"),
    arn:       str = Query(default="ALL"),
    search:    str = Query(default=""),
    city:      str = Query(default=""),
    page:      int = Query(default=1, ge=1),
    limit:     int = Query(default=50, ge=1, le=500),
    db: sqlite3.Connection = Depends(get_db),
):
    holdings_sql, hold_params = client_holdings_cte_sql(db, registrar, arn)
    filters, filter_params = _client_list_filters(registrar, arn, search, city)
    offset = (page - 1) * limit

    rows = db.execute(
        f"""
        {holdings_sql}
        SELECT
            c.registrar, c.client_uid, c.pan, c.guardian_pan, c.pan_status,
            c.investor_name, c.email, c.mobile,
            c.city, c.state, c.pincode, c.tax_status, c.occupation,
            c.bank_name, c.kyc_status,
            COALESCE(h.scheme_count, 0) AS scheme_count,
            COALESCE(h.total_aum, 0) AS total_aum
        FROM client_master c
        INNER JOIN holdings_agg h
            ON c.client_uid = h.client_uid AND c.registrar = h.registrar
        WHERE COALESCE(c.pan_status, 'ok') = 'ok'
        {" AND " + " AND ".join(filters) if filters else ""}
        ORDER BY total_aum DESC NULLS LAST
        LIMIT ? OFFSET ?
        """,
        hold_params + filter_params + [limit, offset],
    ).fetchall()

    total = count_active_clients(db, registrar, arn)

    return {
        "page": page,
        "limit": limit,
        "total": total,
        "data": [dict(r) for r in rows],
    }


def _profile_for_pan(db: sqlite3.Connection, pan: str, arn: str) -> dict:
    client = db.execute(
        "SELECT * FROM client_master WHERE pan = ? LIMIT 1", (pan,)
    ).fetchone()
    if not client:
        raise HTTPException(status_code=404, detail=f"Client with PAN {pan} not found")
    return _profile_for_uid(db, client["client_uid"], arn, client_row=client)


def _profile_for_uid(
    db: sqlite3.Connection,
    client_uid: str,
    arn: str,
    *,
    client_row: sqlite3.Row | None = None,
) -> dict:
    if client_row is None:
        client_row = db.execute(
            "SELECT * FROM client_master WHERE client_uid = ? LIMIT 1",
            (client_uid,),
        ).fetchone()
    if not client_row:
        raise HTTPException(
            status_code=404,
            detail=f"Client {client_uid} not found",
        )

    pan = client_row["pan"]
    hold_filters, hold_params = ["client_uid = ?"], [client_uid]
    if arn != "ALL":
        hold_filters.append("broker_code = ?")
        hold_params.append(arn)

    holdings = db.execute(
        f"""
        SELECT scheme_name, amc_code, closing_units, current_value, nav, report_date, registrar
        FROM portfolios
        WHERE {" AND ".join(hold_filters)}
          AND report_date = (
              SELECT MAX(p2.report_date) FROM portfolios p2
              WHERE p2.folio_no = portfolios.folio_no
                AND p2.scheme_code = portfolios.scheme_code
                AND p2.registrar = portfolios.registrar
          )
        ORDER BY current_value DESC
        """,
        hold_params,
    ).fetchall()

    txn_filters, txn_params = ["client_uid = ?"], [client_uid]
    if arn != "ALL":
        txn_filters.append("broker_code = ?")
        txn_params.append(arn)

    txn_summary = db.execute(
        f"""
        SELECT trxn_type, COUNT(*) as count, ROUND(SUM(amount),2) as total_amount
        FROM transactions
        WHERE {" AND ".join(txn_filters)}
        GROUP BY trxn_type
        ORDER BY total_amount DESC
        """,
        txn_params,
    ).fetchall()

    recent_txns = db.execute(
        f"""
        SELECT scheme_name, trxn_type, trade_date, ROUND(units,4) as units,
               ROUND(amount,2) as amount, registrar
        FROM transactions
        WHERE {" AND ".join(txn_filters)}
        ORDER BY trade_date DESC
        LIMIT 10
        """,
        txn_params,
    ).fetchall()

    return {
        "client": dict(client_row),
        "holdings": [dict(r) for r in holdings],
        "transaction_summary": [dict(r) for r in txn_summary],
        "recent_transactions": [dict(r) for r in recent_txns],
    }


@router.get("/by-uid/{client_uid}")
def get_client_by_uid(
    client_uid: str,
    arn: str = Query(default="ALL"),
    db: sqlite3.Connection = Depends(get_db),
):
    return _profile_for_uid(db, client_uid, arn)


@router.get("/{pan}")
def get_client_profile(
    pan: str,
    arn: str = Query(default="ALL"),
    db: sqlite3.Connection = Depends(get_db),
):
    """Full investor profile by PAN (alias when client_uid is P-{pan})."""
    return _profile_for_pan(db, pan, arn)
