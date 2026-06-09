"""Load CAMS WBR39 scheme master from reports.db."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from services.ingestion.config import REGISTRAR_CAMS
from services.ingestion.loaders.io import read_dbf
from services.ingestion.utils.coerce import as_text, as_text_required
from services.ingestion.warehouse.models import AmcRow, SchemeRow

LATEST_WBR39_SQL = """
SELECT mf.local_path, msg.mail_received_at
FROM report_metadata rm
JOIN message_files mf ON mf.message_id = rm.message_id
JOIN messages msg ON msg.message_id = rm.message_id
WHERE rm.report_no = 'WBR39'
  AND msg.deleted = 0
ORDER BY msg.mail_received_at DESC
LIMIT 1
"""


@dataclass(frozen=True)
class CamsLoadResult:
    source_path: Path
    mail_received_at: str
    amc_rows: list[AmcRow]
    scheme_rows: list[SchemeRow]


def resolve_latest_wbr39_path(
    reports_db: Path,
    downloads_root: Path,
) -> tuple[Path, str]:
    conn = sqlite3.connect(reports_db)
    try:
        row = conn.execute(LATEST_WBR39_SQL).fetchone()
    finally:
        conn.close()

    if row is None:
        raise FileNotFoundError(f"No WBR39 report found in {reports_db}")

    local_path, mail_received_at = row
    dbf_path = downloads_root / local_path
    if not dbf_path.is_file():
        raise FileNotFoundError(f"WBR39 DBF not found: {dbf_path}")

    return dbf_path, mail_received_at


def map_wbr39_to_rows(df: pd.DataFrame) -> tuple[list[AmcRow], list[SchemeRow]]:
    required = {"amc_code", "amc", "sch_code", "sch_name", "asset_clas", "isin_no"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"WBR39 missing expected columns: {sorted(missing)}")

    work = df.copy()
    work["amc_code"] = work["amc_code"].astype("string").str.strip()
    work["sch_code"] = work["sch_code"].astype("string").str.strip()
    work["prod_code"] = work["amc_code"] + work["sch_code"]

    amc_df = (
        work[["amc_code", "amc"]]
        .drop_duplicates(subset=["amc_code"])
        .rename(columns={"amc": "amc_name"})
    )
    amc_rows = [
        AmcRow(
            registrar=REGISTRAR_CAMS,
            amc_code=as_text_required(row.amc_code, "amc_code"),
            amc_name=as_text_required(row.amc_name, "amc_name"),
        )
        for row in amc_df.itertuples(index=False)
    ]

    scheme_rows = [
        SchemeRow(
            registrar=REGISTRAR_CAMS,
            prod_code=as_text_required(row.prod_code, "prod_code"),
            amc_code=as_text_required(row.amc_code, "amc_code"),
            scheme_code=as_text_required(row.sch_code, "sch_code"),
            scheme_name=as_text_required(row.sch_name, "sch_name"),
            asset_class=as_text(row.asset_clas),
            isin_no=as_text(row.isin_no),
        )
        for row in work.itertuples(index=False)
    ]

    return amc_rows, scheme_rows


def load_cams_wbr39(
    reports_db: Path,
    downloads_root: Path,
) -> CamsLoadResult:
    dbf_path, mail_received_at = resolve_latest_wbr39_path(reports_db, downloads_root)
    df = read_dbf(dbf_path)
    amc_rows, scheme_rows = map_wbr39_to_rows(df)
    return CamsLoadResult(
        source_path=dbf_path,
        mail_received_at=mail_received_at,
        amc_rows=amc_rows,
        scheme_rows=scheme_rows,
    )
