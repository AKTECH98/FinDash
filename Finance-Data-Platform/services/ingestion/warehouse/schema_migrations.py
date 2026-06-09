"""One-time warehouse schema migrations for type normalization and column renames."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from typing import Any

from services.ingestion.utils.coerce import as_float, as_percentage
from services.ingestion.utils.dates import datetime_to_iso, report_date_to_iso

WAREHOUSE_SCHEMA_VERSION = 1


def run_warehouse_schema_migrations(conn: sqlite3.Connection) -> None:
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if version >= WAREHOUSE_SCHEMA_VERSION:
        return

    with conn:
        _rename_transactions_load_column(conn)
        _backfill_values(conn)
        conn.execute(f"PRAGMA user_version = {WAREHOUSE_SCHEMA_VERSION}")


def _table_exists(conn: sqlite3.Connection, table: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
        (table,),
    ).fetchone()
    return row is not None


def _table_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    if not _table_exists(conn, table):
        return set()
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def _rename_transactions_load_column(conn: sqlite3.Connection) -> None:
    columns = _table_columns(conn, "transactions")
    if "load" in columns and "exit_load" not in columns:
        conn.execute("ALTER TABLE transactions RENAME COLUMN load TO exit_load")


def _backfill_values(conn: sqlite3.Connection) -> None:
    aum_pk = ("registrar", "folio_no", "prod_code", "broker_code", "report_date")
    _backfill_columns(
        conn, "aum_snapshots", ("report_date", "last_report_date"), pk=aum_pk, coerce=report_date_to_iso
    )
    _backfill_columns(
        conn,
        "aum_snapshots",
        ("bal_units", "aum", "nav"),
        pk=aum_pk,
        coerce=lambda value: as_float(value, places=4),
    )

    _backfill_columns(
        conn,
        "investors",
        ("inv_dob", "last_report_date"),
        pk=("investor_uid",),
        coerce=datetime_to_iso,
    )
    _backfill_columns(
        conn,
        "folios",
        ("last_report_date",),
        pk=("registrar", "folio_no"),
        coerce=datetime_to_iso,
    )
    _backfill_columns(
        conn,
        "folio_schemes",
        ("report_date",),
        pk=("registrar", "folio_no", "prod_code"),
        coerce=datetime_to_iso,
    )
    _backfill_columns(
        conn,
        "nominees",
        ("nom_percentage",),
        pk=("registrar", "folio_no", "slot"),
        coerce=as_percentage,
    )
    _backfill_columns(
        conn,
        "investor_field_conflicts",
        ("existing_report_date", "incoming_report_date"),
        pk=("id",),
        coerce=datetime_to_iso,
    )

    txn_pk = ("registrar", "amc_code", "folio_no", "prod_code", "trxn_no", "units")
    _backfill_columns(
        conn,
        "transactions",
        (
            "units",
            "amount",
            "pur_price",
            "tax",
            "total_tax",
            "stt",
            "exit_load",
            "trxn_charge",
            "igst_amt",
            "cgst_amt",
            "sgst_amt",
            "stamp_duty",
        ),
        pk=txn_pk,
        coerce=lambda value: as_float(value, places=4),
    )
    _backfill_columns(
        conn,
        "transactions",
        ("sys_regn_date", "last_report_date", "report_date", "trade_date", "post_date"),
        pk=txn_pk,
        coerce=report_date_to_iso,
    )


def _backfill_columns(
    conn: sqlite3.Connection,
    table: str,
    columns: tuple[str, ...],
    *,
    pk: tuple[str, ...],
    coerce: Callable[[Any], str | float | None],
) -> None:
    if not _table_exists(conn, table):
        return

    table_columns = _table_columns(conn, table)
    where_clause = " AND ".join(f"{name} = ?" for name in pk)
    for column in columns:
        if column not in table_columns:
            continue

        select_cols = ", ".join([*pk, column])
        rows = conn.execute(
            f"SELECT {select_cols} FROM {table} WHERE {column} IS NOT NULL"
        ).fetchall()
        for row in rows:
            old_value = row[column]
            new_value = coerce(old_value)
            if new_value is None:
                continue
            if _values_equal(old_value, new_value):
                continue
            conn.execute(
                f"UPDATE {table} SET {column} = ? WHERE {where_clause}",
                (new_value, *(row[name] for name in pk)),
            )


def _values_equal(old_value: Any, new_value: Any) -> bool:
    if isinstance(new_value, float) and isinstance(old_value, (int, float)):
        return float(old_value) == float(new_value)
    return str(old_value) == str(new_value)
