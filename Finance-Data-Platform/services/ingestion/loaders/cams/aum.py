"""Load CAMS WBR22 AUM snapshots from DBF."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from services.ingestion.config import REGISTRAR_CAMS
from services.ingestion.loaders.io import read_dbf
from services.ingestion.utils.coerce import as_float, as_text
from services.ingestion.utils.dates import report_date_to_iso
from services.ingestion.warehouse.aum_store import AumLoadResult, AumRow, upsert_aum_snapshots


def map_wbr22_dataframe(
    df: pd.DataFrame,
    *,
    broker_code: str,
    fallback_report_date: str | None = None,
) -> list[AumRow]:
    rows: list[AumRow] = []
    seen: set[tuple] = set()
    fallback_iso = report_date_to_iso(fallback_report_date)

    for row in df.itertuples(index=False):
        d = row._asdict()
        prod_code = as_text(d.get("product"))
        folio_no = as_text(d.get("folio"))
        row_broker = as_text(d.get("brok_dlr_c")) or broker_code
        raw_date = as_text(d.get("asset_date"))
        report_date = report_date_to_iso(raw_date) or fallback_iso
        if not all([prod_code, folio_no, row_broker, report_date]):
            continue

        key = (folio_no, prod_code, row_broker, report_date)
        if key in seen:
            continue
        seen.add(key)

        rows.append(
            AumRow(
                registrar=REGISTRAR_CAMS,
                folio_no=folio_no,
                prod_code=prod_code,
                broker_code=row_broker,
                report_date=report_date,
                bal_units=as_float(d.get("units")),
                aum=as_float(d.get("closing_as")),
                nav=as_float(d.get("nav")),
                raw_report_date=raw_date or fallback_report_date,
            )
        )
    return rows


def load_wbr22_into_warehouse(
    conn,
    file_path: Path,
    *,
    source_message_id: str,
    broker_code: str,
    fallback_report_date: str | None = None,
    strict_fk: bool = False,
) -> AumLoadResult:
    df = read_dbf(file_path)
    rows = map_wbr22_dataframe(
        df,
        broker_code=broker_code,
        fallback_report_date=fallback_report_date,
    )
    return upsert_aum_snapshots(
        conn,
        rows,
        source_message_id=source_message_id,
        strict_fk=strict_fk,
    )
