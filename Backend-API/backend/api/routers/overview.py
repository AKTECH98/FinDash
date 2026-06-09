"""
overview.py — Dashboard overview / KPI endpoint.
GET /api/overview
"""

import sqlite3
from fastapi import APIRouter, Depends, Query
from backend.api.db import get_db
from backend.api.filters import arn_filter, registrar_filter
from backend.api.queries.portfolio_latest import (
    count_active_clients,
    latest_portfolio_predicate,
    portfolio_filters,
    sum_current_aum,
)

router = APIRouter(prefix="/api/overview", tags=["Overview"])


@router.get("")
def get_overview(
    registrar: str = Query(default="ALL", description="CAMS | KFINTECH | ALL"),
    arn: str = Query(default="ALL"),
    db: sqlite3.Connection = Depends(get_db),
):
    reg_p, reg_params = registrar_filter(registrar, "p.registrar")
    arn_p, arn_params = arn_filter(arn, "p.broker_code")
    port_filters = f"{reg_p} {arn_p}"
    port_params = reg_params + arn_params
    latest_pred = latest_portfolio_predicate("p")

    total_aum = sum_current_aum(db, registrar, arn)
    client_count = count_active_clients(db, registrar, arn)

    scheme_extra, scheme_params = portfolio_filters(registrar, arn, prefix="p")
    scheme_count = db.execute(
        f"""
        SELECT COUNT(DISTINCT p.scheme_name)
        FROM portfolios p
        WHERE p.current_value IS NOT NULL
          AND {latest_pred}
          {scheme_extra}
        """,
        scheme_params,
    ).fetchone()[0]

    txn_filters, txn_params = [], []
    if registrar != "ALL":
        txn_filters.append("registrar = ?")
        txn_params.append(registrar)
    arn_t, arn_t_params = arn_filter(arn, "broker_code")
    if arn_t:
        txn_filters.append("broker_code = ?")
        txn_params.extend(arn_t_params)
    txn_where = ("WHERE " + " AND ".join(txn_filters)) if txn_filters else ""

    txn_count = db.execute(
        f"SELECT COUNT(*) FROM transactions {txn_where}", txn_params
    ).fetchone()[0]

    recent_filters = list(txn_filters)
    recent_filters.append("trade_date >= date('now', '-30 days')")
    recent_where = "WHERE " + " AND ".join(recent_filters)
    recent_txns = db.execute(
        f"SELECT COUNT(*) FROM transactions {recent_where}", txn_params
    ).fetchone()[0]

    aum_by_reg = db.execute(f"""
        SELECT p.registrar, COALESCE(SUM(p.current_value), 0) as aum
        FROM portfolios p
        WHERE p.current_value IS NOT NULL
          AND {latest_pred}
          {port_filters}
        GROUP BY p.registrar
    """, port_params).fetchall()

    top_schemes = db.execute(f"""
        SELECT scheme_name, ROUND(SUM(current_value), 2) as aum
        FROM portfolios p
        WHERE current_value IS NOT NULL
          AND {latest_pred}
          {port_filters}
        GROUP BY scheme_name
        ORDER BY aum DESC
        LIMIT 5
    """, port_params).fetchall()

    return {
        "total_aum":               total_aum,
        "client_count":            client_count,
        "scheme_count":            scheme_count,
        "transaction_count":       txn_count,
        "recent_transactions_30d": recent_txns,
        "aum_by_registrar":        [dict(r) for r in aum_by_reg],
        "top_schemes":             [dict(r) for r in top_schemes],
    }
