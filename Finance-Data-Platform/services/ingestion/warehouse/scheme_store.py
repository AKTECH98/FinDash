"""Scheme master replace loads."""

from __future__ import annotations

import sqlite3

from services.ingestion.warehouse.connection import utc_now_iso
from services.ingestion.warehouse.models import AmcRow, SchemeRow


def replace_registrar_data(
    conn: sqlite3.Connection,
    registrar: str,
    amc_rows: list[AmcRow],
    scheme_rows: list[SchemeRow],
    *,
    timestamp: str | None = None,
) -> None:
    ts = timestamp or utc_now_iso()
    with conn:
        conn.execute("DELETE FROM schemes WHERE registrar = ?", (registrar,))
        conn.execute("DELETE FROM amc WHERE registrar = ?", (registrar,))

        conn.executemany(
            """
            INSERT INTO amc (registrar, amc_code, amc_name, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            [(row.registrar, row.amc_code, row.amc_name, ts, ts) for row in amc_rows],
        )
        conn.executemany(
            """
            INSERT INTO schemes (
                registrar, prod_code, amc_code, scheme_code, scheme_name,
                asset_class, isin_no, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    row.registrar,
                    row.prod_code,
                    row.amc_code,
                    row.scheme_code,
                    row.scheme_name,
                    row.asset_class,
                    row.isin_no,
                    ts,
                    ts,
                )
                for row in scheme_rows
            ],
        )
