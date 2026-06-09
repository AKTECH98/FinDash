"""Load KFintech MFSD201/MFSD307 transactions from CSV."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from services.ingestion.config import REGISTRAR_KFINTECH
from services.ingestion.loaders.io import read_csv
from services.ingestion.utils.coerce import as_float, pick_col
from services.ingestion.utils.dates import report_date_to_iso
from services.ingestion.warehouse.transaction_store import TransactionLoadResult, TransactionRow, upsert_transactions


def map_kfintech_transaction_dataframe(df: pd.DataFrame) -> list[TransactionRow]:
    rows: list[TransactionRow] = []
    seen: set[tuple] = set()

    for row in df.itertuples(index=False):
        d = row._asdict()
        amc_code = pick_col(d, "fund")
        folio_no = pick_col(d, "folio_number")
        prod_code = pick_col(d, "product_code")
        trxn_no = pick_col(d, "transaction_number")
        units = as_float(d.get("units"))
        if not all([amc_code, folio_no, prod_code, trxn_no]) or units is None:
            continue

        key = (amc_code, folio_no, prod_code, trxn_no, units)
        if key in seen:
            continue
        seen.add(key)

        trxn_type = " ".join(
            part
            for part in (pick_col(d, "transaction_description"), pick_col(d, "transaction_type"))
            if part
        ) or None

        rows.append(
            TransactionRow(
                registrar=REGISTRAR_KFINTECH,
                amc_code=amc_code,
                folio_no=folio_no,
                prod_code=prod_code,
                trxn_no=trxn_no,
                units=units,
                trxn_mode=pick_col(d, "transaction_mode"),
                trxn_status=pick_col(d, "transaction_status"),
                trade_date=report_date_to_iso(pick_col(d, "transaction_date")),
                post_date=report_date_to_iso(pick_col(d, "process_date")),
                pur_price=as_float(d.get("price")),
                amount=as_float(d.get("amount")),
                broker_code=pick_col(d, "agent_code"),
                sub_broker_code=pick_col(d, "sub_broker_code"),
                report_date=report_date_to_iso(pick_col(d, "report_date")),
                tax=as_float(d.get("tdsamount")),
                remarks=pick_col(d, "remarks"),
                reinvest_flag=pick_col(d, "dividend_option"),
                stt=as_float(d.get("stt")),
                exit_load=as_float(d.get("load_amount")),
                trxn_type=trxn_type,
                trxn_charge=as_float(d.get("trcharges")),
                sip_trxn_no=pick_col(d, "sipregslno"),
                euin=pick_col(d, "euin"),
                sys_regn_date=report_date_to_iso(pick_col(d, "sip_regn_date")),
                acc_no=pick_col(d, "bank_acno"),
                bank_name=pick_col(d, "instrument_bank"),
                stamp_duty=as_float(d.get("stamp_duty_charges")),
            )
        )
    return rows


def load_kfintech_transactions_into_warehouse(
    conn,
    csv_path: Path,
    *,
    source_message_id: str,
    strict_fk: bool = False,
) -> TransactionLoadResult:
    df = read_csv(csv_path)
    rows = map_kfintech_transaction_dataframe(df)
    return upsert_transactions(
        conn,
        rows,
        source_message_id=source_message_id,
        strict_fk=strict_fk,
    )
