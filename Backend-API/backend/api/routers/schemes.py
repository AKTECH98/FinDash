"""
schemes.py — Scheme master endpoint.
GET /api/schemes
"""

import sqlite3
from fastapi import APIRouter, Depends, Query
from backend.api.db import get_db

router = APIRouter(prefix="/api/schemes", tags=["Schemes"])


@router.get("")
def get_schemes(
    registrar:   str = Query(default="ALL"),
    arn:         str = Query(default="ALL"),
    search:      str = Query(default=""),
    scheme_type: str = Query(default=""),
    amc:         str = Query(default=""),
    page:        int = Query(default=1, ge=1),
    limit:       int = Query(default=100, ge=1, le=1000),
    db: sqlite3.Connection = Depends(get_db),
):
    filters, params = [], []
    if registrar != "ALL":
        filters.append("s.registrar = ?")
        params.append(registrar)
    if arn != "ALL":
        filters.append("""
            EXISTS (
                SELECT 1 FROM portfolios p
                WHERE p.scheme_code = s.scheme_code
                  AND p.registrar = s.registrar
                  AND p.broker_code = ?
            )
        """)
        params.append(arn)
    if search:
        filters.append("(s.scheme_name LIKE ? OR s.scheme_code LIKE ?)")
        params.extend([f"%{search}%", f"%{search}%"])
    if scheme_type:
        filters.append("s.scheme_type LIKE ?")
        params.append(f"%{scheme_type}%")
    if amc:
        filters.append("s.amc_code = ?")
        params.append(amc)

    where = ("WHERE " + " AND ".join(filters)) if filters else ""
    offset = (page - 1) * limit

    rows = db.execute(f"""
        SELECT s.registrar, s.amc_code, s.amc_name, s.scheme_code, s.scheme_name, s.scheme_type, s.isin
        FROM scheme_master s
        {where}
        ORDER BY s.amc_name, s.scheme_name
        LIMIT ? OFFSET ?
    """, params + [limit, offset]).fetchall()

    total = db.execute(f"""
        SELECT COUNT(*) FROM scheme_master s {where}
    """, params).fetchone()[0]

    types = db.execute(
        "SELECT DISTINCT scheme_type FROM scheme_master ORDER BY scheme_type"
    ).fetchall()

    return {
        "page": page, "limit": limit, "total": total,
        "data": [dict(r) for r in rows],
        "scheme_types": [r["scheme_type"] for r in types if r["scheme_type"]],
    }
