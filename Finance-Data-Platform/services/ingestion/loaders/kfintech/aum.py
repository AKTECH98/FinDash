"""Load KFintech MFSD203/MFSD310 AUM snapshots from CSV."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from services.ingestion.config import REGISTRAR_KFINTECH
from services.ingestion.loaders.io import read_csv
from services.ingestion.utils.coerce import as_float, pick_col
from services.ingestion.utils.dates import report_date_to_iso
from services.ingestion.warehouse.aum_store import AumLoadResult, AumRow, upsert_aum_snapshots


def map_kfintech_aum_dataframe(df: pd.DataFrame) -> list[AumRow]:
    rows: list[AumRow] = []
    seen: set[tuple] = set()

    for row in df.itertuples(index=False):
        d = row._asdict()
        prod_code = pick_col(d, "product_code")
        folio_no = pick_col(d, "folio_number")
        broker_code = pick_col(d, "agent_code")
        raw_date = pick_col(d, "report_date")
        report_date = report_date_to_iso(raw_date)
        if not all([prod_code, folio_no, broker_code, report_date]):
            continue

        key = (folio_no, prod_code, broker_code, report_date)
        if key in seen:
            continue
        seen.add(key)

        rows.append(
            AumRow(
                registrar=REGISTRAR_KFINTECH,
                folio_no=folio_no,
                prod_code=prod_code,
                broker_code=broker_code,
                report_date=report_date,
                bal_units=as_float(d.get("balance")),
                aum=as_float(d.get("aum")),
                nav=as_float(d.get("nav")),
                raw_report_date=raw_date,
            )
        )
    return rows


def load_kfintech_aum_into_warehouse(
    conn,
    file_path: Path,
    *,
    source_message_id: str,
    strict_fk: bool = False,
) -> AumLoadResult:
    df = read_csv(file_path)
    rows = map_kfintech_aum_dataframe(df)
    return upsert_aum_snapshots(
        conn,
        rows,
        source_message_id=source_message_id,
        strict_fk=strict_fk,
    )
