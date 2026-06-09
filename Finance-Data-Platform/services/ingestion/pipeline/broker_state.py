"""Broker sync state helpers."""

from __future__ import annotations

import sqlite3

from services.ingestion.warehouse.connection import utc_now_iso


def ensure_broker(conn: sqlite3.Connection, registrar: str, broker_code: str) -> None:
    conn.execute(
        """
        INSERT OR IGNORE INTO brokers (registrar, broker_code, created_at)
        VALUES (?, ?, ?)
        """,
        (registrar, broker_code, utc_now_iso()),
    )
    conn.execute(
        """
        INSERT OR IGNORE INTO broker_sync_state (registrar, broker_code, updated_at)
        VALUES (?, ?, ?)
        """,
        (registrar, broker_code, utc_now_iso()),
    )
    conn.commit()


def get_sync_state(conn: sqlite3.Connection, registrar: str, broker_code: str) -> sqlite3.Row:
    row = conn.execute(
        """
        SELECT * FROM broker_sync_state
        WHERE registrar = ? AND broker_code = ?
        """,
        (registrar, broker_code),
    ).fetchone()
    if row is None:
        raise RuntimeError(f"Missing broker_sync_state for {registrar}/{broker_code}")
    return row


def update_sync_state(
    conn: sqlite3.Connection,
    registrar: str,
    broker_code: str,
    *,
    stage2_completed: bool = False,
    investor_to_date: str | None = None,
    transaction_to_date: str | None = None,
    investor_message_id: str | None = None,
    transaction_message_id: str | None = None,
    aum_to_date: str | None = None,
    aum_message_id: str | None = None,
) -> None:
    ts = utc_now_iso()
    conn.execute(
        """
        UPDATE broker_sync_state SET
            stage2_completed_at = COALESCE(?, stage2_completed_at),
            investor_last_to_date = COALESCE(?, investor_last_to_date),
            transaction_last_to_date = COALESCE(?, transaction_last_to_date),
            investor_last_message_id = COALESCE(?, investor_last_message_id),
            transaction_last_message_id = COALESCE(?, transaction_last_message_id),
            aum_last_to_date = COALESCE(?, aum_last_to_date),
            aum_last_message_id = COALESCE(?, aum_last_message_id),
            updated_at = ?
        WHERE registrar = ? AND broker_code = ?
        """,
        (
            ts if stage2_completed else None,
            investor_to_date,
            transaction_to_date,
            investor_message_id,
            transaction_message_id,
            aum_to_date,
            aum_message_id,
            ts,
            registrar,
            broker_code,
        ),
    )
    conn.commit()


def is_already_ingested(conn: sqlite3.Connection, message_id: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM ingested_source_files WHERE message_id = ?",
        (message_id,),
    ).fetchone()
    return row is not None
