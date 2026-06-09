"""Upsert AUM snapshots with historical retention by report_date."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from services.ingestion.utils.dates import report_date_to_iso
from services.ingestion.warehouse.connection import utc_now_iso


@dataclass
class AumRow:
    registrar: str
    folio_no: str
    prod_code: str
    broker_code: str
    report_date: str
    bal_units: float | None = None
    aum: float | None = None
    nav: float | None = None
    raw_report_date: str | None = None


@dataclass
class AumLoadResult:
    rows_read: int = 0
    rows_inserted: int = 0
    rows_updated: int = 0
    rows_skipped: int = 0
    errors: int = 0


def upsert_aum_snapshots(
    conn: sqlite3.Connection,
    rows: list[AumRow],
    *,
    source_message_id: str,
    strict_fk: bool = False,
) -> AumLoadResult:
    result = AumLoadResult(rows_read=len(rows))
    ts = utc_now_iso()

    with conn:
        for row in rows:
            scheme_ok = conn.execute(
                "SELECT 1 FROM schemes WHERE registrar = ? AND prod_code = ?",
                (row.registrar, row.prod_code),
            ).fetchone()
            if scheme_ok is None:
                result.errors += 1
                if strict_fk:
                    raise ValueError(f"Unknown scheme prod_code={row.prod_code}")
                continue

            fs_ok = conn.execute(
                """
                SELECT 1 FROM folio_schemes
                WHERE registrar = ? AND folio_no = ? AND prod_code = ?
                """,
                (row.registrar, row.folio_no, row.prod_code),
            ).fetchone()
            if fs_ok is None:
                result.errors += 1
                if strict_fk:
                    raise ValueError(
                        f"Missing folio_schemes for folio={row.folio_no} prod={row.prod_code}"
                    )
                continue

            existing = conn.execute(
                """
                SELECT 1 FROM aum_snapshots
                WHERE registrar = ? AND folio_no = ? AND prod_code = ?
                  AND broker_code = ? AND report_date = ?
                """,
                (
                    row.registrar,
                    row.folio_no,
                    row.prod_code,
                    row.broker_code,
                    row.report_date,
                ),
            ).fetchone()

            values = (
                row.bal_units,
                row.aum,
                row.nav,
                source_message_id,
                report_date_to_iso(row.raw_report_date or row.report_date),
                ts,
            )

            if existing is None:
                conn.execute(
                    """
                    INSERT INTO aum_snapshots (
                        registrar, folio_no, prod_code, broker_code, report_date,
                        bal_units, aum, nav, last_source_message_id, last_report_date,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        row.registrar,
                        row.folio_no,
                        row.prod_code,
                        row.broker_code,
                        row.report_date,
                        *values,
                        ts,
                    ),
                )
                result.rows_inserted += 1
            else:
                conn.execute(
                    """
                    UPDATE aum_snapshots SET
                        bal_units = ?, aum = ?, nav = ?,
                        last_source_message_id = ?, last_report_date = ?,
                        updated_at = ?
                    WHERE registrar = ? AND folio_no = ? AND prod_code = ?
                      AND broker_code = ? AND report_date = ?
                    """,
                    (
                        *values,
                        row.registrar,
                        row.folio_no,
                        row.prod_code,
                        row.broker_code,
                        row.report_date,
                    ),
                )
                result.rows_updated += 1

    return result
