"""Load CAMS WBR2 transactions from DBF."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from services.ingestion.config import REGISTRAR_CAMS
from services.ingestion.loaders.io import read_dbf
from services.ingestion.utils.coerce import as_float, as_text
from services.ingestion.utils.dates import report_date_to_iso
from services.ingestion.warehouse.transaction_store import TransactionLoadResult, TransactionRow, upsert_transactions


def map_wbr2_dataframe(df: pd.DataFrame) -> list[TransactionRow]:
    rows: list[TransactionRow] = []
    seen: set[tuple] = set()

    for row in df.itertuples(index=False):
        d = row._asdict()
        amc_code = as_text(d.get("amc_code"))
        folio_no = as_text(d.get("folio_no"))
        prod_code = as_text(d.get("prodcode"))
        trxn_no = as_text(d.get("trxnno"))
        units = as_float(d.get("units"))
        if not all([amc_code, folio_no, prod_code, trxn_no]) or units is None:
            continue

        key = (amc_code, folio_no, prod_code, trxn_no, units)
        if key in seen:
            continue
        seen.add(key)

        trxn_type = " ".join(
            part for part in (as_text(d.get("trxn_type_")), as_text(d.get("trxn_suffi"))) if part
        ) or None

        rows.append(
            TransactionRow(
                registrar=REGISTRAR_CAMS,
                amc_code=amc_code,
                folio_no=folio_no,
                prod_code=prod_code,
                trxn_no=trxn_no,
                units=units,
                trxn_type_code=as_text(d.get("trxntype")),
                trxn_mode=as_text(d.get("trxnmode")),
                trxn_status=as_text(d.get("trxnstat")),
                trade_date=report_date_to_iso(as_text(d.get("traddate"))),
                post_date=report_date_to_iso(as_text(d.get("postdate"))),
                pur_price=as_float(d.get("purprice")),
                amount=as_float(d.get("amount")),
                broker_code=as_text(d.get("brokcode")),
                sub_broker_code=as_text(d.get("subbrok")),
                report_date=report_date_to_iso(as_text(d.get("rep_date"))),
                trxn_nature=as_text(d.get("trxn_natur")),
                tax=as_float(d.get("tax")),
                total_tax=as_float(d.get("total_tax")),
                micr_no=as_text(d.get("micr_no")),
                remarks=as_text(d.get("remarks")),
                reinvest_flag=as_text(d.get("reinvest_f")),
                stt=as_float(d.get("stt")),
                exit_load=as_float(d.get("load")),
                trxn_type=trxn_type,
                trxn_charge=as_float(d.get("trxn_charg")),
                sip_trxn_no=as_text(d.get("siptrxnno")),
                euin=as_text(d.get("euin")),
                sys_regn_date=report_date_to_iso(as_text(d.get("sys_regn_d"))),
                acc_no=as_text(d.get("ac_no")),
                bank_name=as_text(d.get("bank_name")),
                gst_state_code=as_text(d.get("gst_state_")),
                igst_amt=as_float(d.get("igst_amoun")),
                cgst_amt=as_float(d.get("cgst_amoun")),
                sgst_amt=as_float(d.get("sgst_amoun")),
                stamp_duty=as_float(d.get("stamp_duty")),
            )
        )
    return rows


def load_wbr2_into_warehouse(
    conn,
    dbf_path: Path,
    *,
    source_message_id: str,
    strict_fk: bool = False,
) -> TransactionLoadResult:
    df = read_dbf(dbf_path)
    rows = map_wbr2_dataframe(df)
    return upsert_transactions(
        conn,
        rows,
        source_message_id=source_message_id,
        strict_fk=strict_fk,
    )
