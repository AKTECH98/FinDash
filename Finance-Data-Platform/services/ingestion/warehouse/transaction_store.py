"""Upsert transactions with latest-wins semantics."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from services.ingestion.warehouse.connection import utc_now_iso


@dataclass
class TransactionRow:
    registrar: str
    amc_code: str
    folio_no: str
    prod_code: str
    trxn_no: str
    units: float
    trxn_type_code: str | None = None
    trxn_mode: str | None = None
    trxn_status: str | None = None
    trade_date: str | None = None
    post_date: str | None = None
    pur_price: float | None = None
    amount: float | None = None
    broker_code: str | None = None
    sub_broker_code: str | None = None
    report_date: str | None = None
    trxn_nature: str | None = None
    tax: float | None = None
    total_tax: float | None = None
    micr_no: str | None = None
    remarks: str | None = None
    reinvest_flag: str | None = None
    stt: float | None = None
    exit_load: float | None = None
    trxn_type: str | None = None
    trxn_charge: float | None = None
    sip_trxn_no: str | None = None
    euin: str | None = None
    sys_regn_date: str | None = None
    acc_no: str | None = None
    bank_name: str | None = None
    gst_state_code: str | None = None
    igst_amt: float | None = None
    cgst_amt: float | None = None
    sgst_amt: float | None = None
    stamp_duty: float | None = None


@dataclass
class TransactionLoadResult:
    rows_read: int = 0
    rows_inserted: int = 0
    rows_updated: int = 0
    rows_skipped: int = 0
    errors: int = 0


def _is_newer(incoming: str | None, existing: str | None) -> bool:
    return (incoming or "") >= (existing or "")


def upsert_transactions(
    conn: sqlite3.Connection,
    rows: list[TransactionRow],
    *,
    source_message_id: str,
    strict_fk: bool = False,
) -> TransactionLoadResult:
    result = TransactionLoadResult(rows_read=len(rows))
    ts = utc_now_iso()

    with conn:
        for row in rows:
            fk_ok = conn.execute(
                """
                SELECT 1 FROM schemes
                WHERE registrar = ? AND prod_code = ?
                """,
                (row.registrar, row.prod_code),
            ).fetchone()
            if fk_ok is None:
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
                SELECT last_report_date FROM transactions
                WHERE registrar = ? AND amc_code = ? AND folio_no = ?
                  AND prod_code = ? AND trxn_no = ? AND units = ?
                """,
                (
                    row.registrar,
                    row.amc_code,
                    row.folio_no,
                    row.prod_code,
                    row.trxn_no,
                    row.units,
                ),
            ).fetchone()

            values = (
                row.trxn_type_code,
                row.trxn_mode,
                row.trxn_status,
                row.trade_date,
                row.post_date,
                row.pur_price,
                row.amount,
                row.broker_code,
                row.sub_broker_code,
                row.report_date,
                row.trxn_nature,
                row.tax,
                row.total_tax,
                row.micr_no,
                row.remarks,
                row.reinvest_flag,
                row.stt,
                row.exit_load,
                row.trxn_type,
                row.trxn_charge,
                row.sip_trxn_no,
                row.euin,
                row.sys_regn_date,
                row.acc_no,
                row.bank_name,
                row.gst_state_code,
                row.igst_amt,
                row.cgst_amt,
                row.sgst_amt,
                row.stamp_duty,
                source_message_id,
                row.report_date,
                ts,
            )

            if existing is None:
                conn.execute(
                    """
                    INSERT INTO transactions (
                        registrar, amc_code, folio_no, prod_code, trxn_no, units,
                        trxn_type_code, trxn_mode, trxn_status, trade_date, post_date,
                        pur_price, amount, broker_code, sub_broker_code, report_date,
                        trxn_nature, tax, total_tax, micr_no, remarks, reinvest_flag,
                        stt, exit_load, trxn_type, trxn_charge, sip_trxn_no, euin,
                        sys_regn_date, acc_no, bank_name, gst_state_code,
                        igst_amt, cgst_amt, sgst_amt, stamp_duty,
                        last_source_message_id, last_report_date, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        row.registrar,
                        row.amc_code,
                        row.folio_no,
                        row.prod_code,
                        row.trxn_no,
                        row.units,
                        *values,
                        ts,
                    ),
                )
                result.rows_inserted += 1
            elif _is_newer(row.report_date, existing["last_report_date"]):
                conn.execute(
                    """
                    UPDATE transactions SET
                        trxn_type_code = ?, trxn_mode = ?, trxn_status = ?,
                        trade_date = ?, post_date = ?, pur_price = ?, amount = ?,
                        broker_code = ?, sub_broker_code = ?, report_date = ?,
                        trxn_nature = ?, tax = ?, total_tax = ?, micr_no = ?,
                        remarks = ?, reinvest_flag = ?, stt = ?, exit_load = ?,
                        trxn_type = ?, trxn_charge = ?, sip_trxn_no = ?, euin = ?,
                        sys_regn_date = ?, acc_no = ?, bank_name = ?,
                        gst_state_code = ?, igst_amt = ?, cgst_amt = ?, sgst_amt = ?,
                        stamp_duty = ?, last_source_message_id = ?,
                        last_report_date = ?, updated_at = ?
                    WHERE registrar = ? AND amc_code = ? AND folio_no = ?
                      AND prod_code = ? AND trxn_no = ? AND units = ?
                    """,
                    (
                        *values,
                        row.registrar,
                        row.amc_code,
                        row.folio_no,
                        row.prod_code,
                        row.trxn_no,
                        row.units,
                    ),
                )
                result.rows_updated += 1
            else:
                result.rows_skipped += 1

    return result
