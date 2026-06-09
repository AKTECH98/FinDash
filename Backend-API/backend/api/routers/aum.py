"""
aum.py — AUM breakdown and growth endpoints.
GET /api/aum          — AUM by AMC / Scheme / Client
GET /api/aum/growth   — AUM over time (as-of snapshots + portfolios)
"""

import sqlite3
from fastapi import APIRouter, Depends, Query
from backend.api.db import get_db
from backend.api.queries.portfolio_latest import (
    LATEST_CTE,
    append_current_point,
    aum_growth_series,
    latest_report_date,
    portfolio_filters,
    sum_current_aum,
)

router = APIRouter(prefix="/api/aum", tags=["AUM"])


@router.get("")
def get_aum(
    group_by: str = Query(default="scheme", description="amc | scheme | client | city"),
    registrar: str = Query(default="ALL", description="CAMS | KFINTECH | ALL"),
    arn: str = Query(default="ALL"),
    db: sqlite3.Connection = Depends(get_db),
):
    extra_where, params = portfolio_filters(registrar, arn)

    group_col = {
        "amc":    "amc_code",
        "scheme": "scheme_name",
        "client": "investor_name",
        "city":   "city",
    }.get(group_by, "scheme_name")

    cte = LATEST_CTE.format(extra_where=extra_where)
    rows = db.execute(f"""
        {cte}
        SELECT
            {group_col}                     AS label,
            registrar,
            COUNT(DISTINCT folio_no)        AS folio_count,
            COUNT(DISTINCT pan)             AS client_count,
            ROUND(SUM(current_value), 2)    AS aum,
            ROUND(SUM(closing_units), 4)    AS total_units
        FROM base
        GROUP BY {group_col}, registrar
        ORDER BY aum DESC
    """, params).fetchall()

    total = db.execute(f"""
        {cte}
        SELECT COALESCE(SUM(current_value), 0) FROM base
    """, params).fetchone()[0]

    return {
        "group_by": group_by,
        "registrar": registrar,
        "total_aum": round(total, 2),
        "data": [dict(r) for r in rows],
    }


@router.get("/growth")
def get_aum_growth(
    registrar: str = Query(default="ALL", description="CAMS | KFINTECH | ALL"),
    arn: str = Query(default="ALL"),
    db: sqlite3.Connection = Depends(get_db),
):
    series = aum_growth_series(db, registrar, arn)
    current_aum = sum_current_aum(db, registrar, arn)
    latest_date = latest_report_date(db, registrar, arn)
    series = append_current_point(db, series, registrar, arn, current_aum, latest_date)

    return {
        "registrar": registrar,
        "current_aum": current_aum,
        "latest_date": latest_date,
        "series": series,
    }


@router.get("/by-amc")
def get_aum_by_amc(
    registrar: str = Query(default="ALL"),
    arn: str = Query(default="ALL"),
    db: sqlite3.Connection = Depends(get_db),
):
    extra_where, params = portfolio_filters(registrar, arn)
    cte = LATEST_CTE.format(extra_where=extra_where)
    rows = db.execute(f"""
        {cte}
        SELECT
            COALESCE(amc_code, 'Unknown') AS amc_code,
            registrar,
            COUNT(DISTINCT scheme_name) AS scheme_count,
            COUNT(DISTINCT folio_no)    AS folio_count,
            ROUND(SUM(current_value), 2) AS aum
        FROM base
        GROUP BY amc_code, registrar
        ORDER BY aum DESC
    """, params).fetchall()
    return {"data": [dict(r) for r in rows]}
