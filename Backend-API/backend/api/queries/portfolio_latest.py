"""Latest-portfolio and AUM growth query helpers."""

from __future__ import annotations

import sqlite3

LATEST_PORTFOLIO_PREDICATE = """
    report_date = (
        SELECT MAX(p2.report_date) FROM portfolios p2
        WHERE p2.folio_no    = {alias}.folio_no
          AND p2.scheme_code = {alias}.scheme_code
          AND p2.registrar   = {alias}.registrar
    )
"""

LATEST_CTE = """
WITH latest_valued AS (
    SELECT
        registrar, folio_no, scheme_code,
        MAX(report_date) AS max_date
    FROM portfolios
    WHERE current_value IS NOT NULL
      AND report_date IS NOT NULL
      AND report_date != ''
      {extra_where}
    GROUP BY registrar, folio_no, scheme_code
),
base AS (
    SELECT p.*
    FROM portfolios p
    INNER JOIN latest_valued lv
        ON p.registrar   = lv.registrar
       AND p.folio_no    = lv.folio_no
       AND p.scheme_code = lv.scheme_code
       AND p.report_date = lv.max_date
    WHERE p.current_value IS NOT NULL
)
"""


def portfolio_filters(
    registrar: str,
    arn: str,
    *,
    prefix: str = "",
) -> tuple[str, list]:
    """Return AND-clauses and params for registrar / ARN on portfolio-like tables."""
    col = f"{prefix}." if prefix else ""
    clauses, params = [], []
    if registrar != "ALL":
        clauses.append(f"{col}registrar = ?")
        params.append(registrar)
    if arn != "ALL":
        clauses.append(f"{col}broker_code = ?")
        params.append(arn)
    extra = (" AND " + " AND ".join(clauses)) if clauses else ""
    return extra, params


def latest_portfolio_predicate(alias: str = "p") -> str:
    return LATEST_PORTFOLIO_PREDICATE.format(alias=alias)


def sum_current_aum(
    conn: sqlite3.Connection,
    registrar: str,
    arn: str,
) -> float:
    """Total AUM from latest row per folio+scheme+registrar (matches overview)."""
    extra_where, params = portfolio_filters(registrar, arn)
    cte = LATEST_CTE.format(extra_where=extra_where)
    row = conn.execute(
        f"{cte} SELECT COALESCE(SUM(current_value), 0) FROM base",
        params,
    ).fetchone()
    return round(float(row[0]), 2)


def _column_exists(conn: sqlite3.Connection, table: str, column: str) -> bool:
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return any(r[1] == column for r in rows)


def count_active_clients(
    conn: sqlite3.Connection,
    registrar: str,
    arn: str,
) -> int:
    """Distinct investors with current holdings (latest portfolio rows)."""
    extra_where, params = portfolio_filters(registrar, arn)
    cte = LATEST_CTE.format(extra_where=extra_where)
    if _column_exists(conn, "portfolios", "client_uid"):
        row = conn.execute(
            f"""
            {cte}
            SELECT COUNT(DISTINCT client_uid)
            FROM base
            WHERE client_uid IS NOT NULL AND client_uid != ''
              AND COALESCE(pan_status, 'ok') = 'ok'
            """,
            params,
        ).fetchone()
    else:
        row = conn.execute(
            f"""
            {cte}
            SELECT COUNT(DISTINCT pan)
            FROM base
            WHERE pan IS NOT NULL AND pan != ''
            """,
            params,
        ).fetchone()
    return int(row[0] or 0)


def client_holdings_cte_sql(
    conn: sqlite3.Connection,
    registrar: str,
    arn: str,
) -> tuple[str, list]:
    """SQL CTE holdings_agg + params for joining client_master."""
    extra_where, params = portfolio_filters(registrar, arn)
    if _column_exists(conn, "portfolios", "client_uid"):
        uid_key = "COALESCE(NULLIF(client_uid, ''), 'P-' || UPPER(REPLACE(pan, ' ', '')))"
        uid_cols = f"{uid_key} AS client_uid, pan, registrar"
        group_cols = uid_key
    else:
        uid_cols = "pan AS client_uid, pan, registrar"
        group_cols = "pan"
    cte = LATEST_CTE.format(extra_where=extra_where)
    sql = f"""
    {cte},
    holdings_agg AS (
        SELECT
            {uid_cols},
            COUNT(DISTINCT scheme_name) AS scheme_count,
            ROUND(SUM(current_value), 2) AS total_aum
        FROM base
        GROUP BY {group_cols}
    )
    """
    return sql, params


def max_snapshot_date(
    conn: sqlite3.Connection,
    registrar: str,
    arn: str,
) -> str | None:
    """Latest report as-of date from aum_snapshots (period AUM reports)."""
    extra, params = portfolio_filters(registrar, arn, prefix="s")
    row = conn.execute(
        f"""
        SELECT MAX(snapshot_date)
        FROM aum_snapshots s
        WHERE snapshot_date IS NOT NULL AND snapshot_date != ''
          {extra}
        """,
        params,
    ).fetchone()
    return row[0] if row and row[0] else None


def latest_report_date(
    conn: sqlite3.Connection,
    registrar: str,
    arn: str,
) -> str | None:
    """Max report_date among latest holdings."""
    extra_where, params = portfolio_filters(registrar, arn, prefix="p")
    pred = latest_portfolio_predicate("p")
    row = conn.execute(
        f"""
        SELECT MAX(p.report_date)
        FROM portfolios p
        WHERE p.current_value IS NOT NULL
          AND p.report_date IS NOT NULL
          AND p.report_date != ''
          AND {pred}
          {extra_where}
        """,
        params,
    ).fetchone()
    return row[0] if row and row[0] else None


def aum_growth_series(
    conn: sqlite3.Connection,
    registrar: str,
    arn: str,
) -> list[dict]:
    """
    As-of AUM time series: per date D, sum latest known value per holding
    (prefer aum_snapshots, else portfolios) where event_date <= D.
    """
    snap_extra, snap_params = portfolio_filters(registrar, arn, prefix="s")
    port_extra, port_params = portfolio_filters(registrar, arn, prefix="p")
    params = snap_params + port_params

    rows = conn.execute(
        f"""
        WITH filt_snap AS (
            SELECT registrar, folio_no, scheme_code, snapshot_date, value
            FROM aum_snapshots s
            WHERE snapshot_date IS NOT NULL AND snapshot_date != ''
              AND value IS NOT NULL
              {snap_extra}
        ),
        filt_port AS (
            SELECT registrar, folio_no, scheme_code, report_date, current_value
            FROM portfolios p
            WHERE report_date IS NOT NULL AND report_date != ''
              AND current_value IS NOT NULL
              {port_extra}
        ),
        dates AS (
            SELECT DISTINCT snapshot_date AS dt FROM filt_snap
            UNION
            SELECT DISTINCT report_date AS dt FROM filt_port
            WHERE NOT EXISTS (SELECT 1 FROM filt_snap)
        ),
        holdings AS (
            SELECT DISTINCT registrar, folio_no, scheme_code FROM filt_snap
            UNION
            SELECT DISTINCT registrar, folio_no, scheme_code FROM filt_port
        ),
        points AS (
            SELECT
                d.dt,
                h.registrar,
                h.folio_no,
                h.scheme_code,
                COALESCE(
                    (
                        SELECT s.value FROM filt_snap s
                        WHERE s.registrar   = h.registrar
                          AND s.folio_no    = h.folio_no
                          AND s.scheme_code = h.scheme_code
                          AND s.snapshot_date <= d.dt
                        ORDER BY s.snapshot_date DESC
                        LIMIT 1
                    ),
                    (
                        SELECT p.current_value FROM filt_port p
                        WHERE p.registrar   = h.registrar
                          AND p.folio_no    = h.folio_no
                          AND p.scheme_code = h.scheme_code
                          AND p.report_date <= d.dt
                        ORDER BY p.report_date DESC
                        LIMIT 1
                    )
                ) AS holding_value
            FROM dates d
            CROSS JOIN holdings h
        )
        SELECT
            dt AS snapshot_date,
            registrar,
            ROUND(SUM(holding_value), 2) AS aum,
            COUNT(DISTINCT folio_no) AS folios
        FROM points
        WHERE holding_value IS NOT NULL
        GROUP BY dt, registrar
        ORDER BY dt ASC, registrar ASC
        """,
        params,
    ).fetchall()

    return [dict(r) for r in rows]


def append_current_point(
    conn: sqlite3.Connection,
    series: list[dict],
    registrar: str,
    arn: str,
    current_aum: float,
    latest_date: str | None,
) -> list[dict]:
    """
    When reconstructed history ends below current holdings AUM, add rows on the
    latest report as-of date (snapshots first, else latest portfolio report_date).
    """
    terminal_date = max_snapshot_date(conn, registrar, arn) or latest_date
    if not terminal_date or current_aum <= 0:
        return series

    totals_by_date: dict[str, float] = {}
    for row in series:
        d = row["snapshot_date"]
        totals_by_date[d] = totals_by_date.get(d, 0) + (row["aum"] or 0)

    max_dt = max(totals_by_date.keys(), default=None) if totals_by_date else None
    last_total = totals_by_date.get(max_dt, 0) if max_dt else 0

    if current_aum <= last_total:
        return series

    series = [r for r in series if r["snapshot_date"] != terminal_date]

    extra_where, params = portfolio_filters(registrar, arn)
    cte = LATEST_CTE.format(extra_where=extra_where)
    rows = conn.execute(
        f"""
        {cte}
        SELECT
            registrar,
            ROUND(SUM(current_value), 2) AS aum,
            COUNT(DISTINCT folio_no) AS folios
        FROM base
        GROUP BY registrar
        """,
        params,
    ).fetchall()

    for r in rows:
        series.append({
            "snapshot_date": terminal_date,
            "registrar": r["registrar"],
            "aum": r["aum"],
            "folios": r["folios"],
        })

    series.sort(key=lambda x: (x["snapshot_date"], x["registrar"]))
    return series
