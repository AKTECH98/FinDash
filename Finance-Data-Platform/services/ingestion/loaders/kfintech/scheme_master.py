"""Load KFintech scheme master from CSV."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from services.ingestion.config import REGISTRAR_KFINTECH
from services.ingestion.loaders.io import read_scheme_csv
from services.ingestion.utils.coerce import as_text, as_text_required
from services.ingestion.warehouse.models import AmcRow, SchemeRow


@dataclass(frozen=True)
class KfintechLoadResult:
    source_path: Path
    amc_rows: list[AmcRow]
    scheme_rows: list[SchemeRow]


def _build_scheme_name(scheme_description: object, plan_description: object) -> str:
    parts = [part for part in (as_text(scheme_description), as_text(plan_description)) if part]
    return " ".join(parts)


def map_kfintech_to_rows(df: pd.DataFrame) -> tuple[list[AmcRow], list[SchemeRow]]:
    required = {
        "product_code",
        "amc_code",
        "amc_name",
        "scheme_code",
        "scheme_description",
        "plan_description",
        "fund_type",
        "isin_number",
    }
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"KFintech scheme master missing expected columns: {sorted(missing)}")

    work = df.copy()
    for col in required:
        work[col] = work[col].astype("string").str.strip()

    required_mask = (
        work["product_code"].notna()
        & (work["product_code"] != "")
        & work["amc_code"].notna()
        & (work["amc_code"] != "")
        & work["scheme_code"].notna()
        & (work["scheme_code"] != "")
    )
    work = work.loc[required_mask].copy()
    work = work.drop_duplicates(subset=["product_code"], keep="last")

    amc_df = work[["amc_code", "amc_name"]].drop_duplicates(subset=["amc_code"])
    amc_rows = [
        AmcRow(
            registrar=REGISTRAR_KFINTECH,
            amc_code=as_text_required(row.amc_code, "amc_code"),
            amc_name=as_text_required(row.amc_name, "amc_name"),
        )
        for row in amc_df.itertuples(index=False)
    ]

    scheme_rows = []
    for row in work.itertuples(index=False):
        scheme_name = _build_scheme_name(row.scheme_description, row.plan_description)
        prod_code = as_text_required(row.product_code, "product_code")
        if not scheme_name:
            scheme_name = prod_code
        scheme_rows.append(
            SchemeRow(
                registrar=REGISTRAR_KFINTECH,
                prod_code=prod_code,
                amc_code=as_text_required(row.amc_code, "amc_code"),
                scheme_code=as_text_required(row.scheme_code, "scheme_code"),
                scheme_name=scheme_name,
                asset_class=as_text(row.fund_type),
                isin_no=as_text(row.isin_number),
            )
        )

    return amc_rows, scheme_rows


def load_kfintech_scheme_master(csv_path: Path) -> KfintechLoadResult:
    df = read_scheme_csv(csv_path)
    amc_rows, scheme_rows = map_kfintech_to_rows(df)
    return KfintechLoadResult(
        source_path=csv_path,
        amc_rows=amc_rows,
        scheme_rows=scheme_rows,
    )
