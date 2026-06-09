"""Per-report date column mapping for mailback metadata from_date / to_date extraction."""

from __future__ import annotations

from typing import NamedTuple

import pandas as pd

from services.mailback.storage.broker_code_registry import detect_report_key

# (from_columns, to_columns) — min across from_columns, max across to_columns.
# None = explicitly no date range in file.
REPORT_DATE_COLUMNS: dict[str, tuple[tuple[str, ...], tuple[str, ...]] | None] = {
    # CAMS DBF
    "WBR2": (("traddate",), ("traddate",)),
    "WBR4": (("rep_date",), ("rep_date",)),
    "WBR9": (("rep_date",), ("rep_date",)),
    "WBR22": (("asset_date",), ("asset_date",)),
    "WBR39": None,
    "WBR49": None,
    # KFintech CSV
    "MFSD201": (("transaction_date", "report_date"), ("transaction_date", "report_date")),
    "MFSD307": (("transaction_date", "report_date"), ("transaction_date", "report_date")),
    "MFSD203": (("report_date",), ("to_date",)),
    "MFSD310": (("report_date",), ("to_date",)),
    "MFSD211": (("report_date",), ("report_date",)),
    "MFSD311": (("report_date",), ("report_date",)),
    "MFSD243": (("start_date",), ("end_date",)),
    "MFSD313": (("start_date",), ("end_date",)),
}

GLOBAL_DATE_COLUMN_FALLBACK: tuple[tuple[str, ...], tuple[str, ...]] = (
    ("report_date", "rep_date", "transaction_date", "traddate", "to_date"),
    ("report_date", "rep_date", "transaction_date", "traddate", "to_date"),
)


class DateRangeColumns(NamedTuple):
    from_columns: tuple[str, ...]
    to_columns: tuple[str, ...]


def format_metadata_date(value: object) -> str | None:
    """Format a parsed date as DD/MM/YYYY for report_metadata storage."""
    if value is None or value is pd.NA:
        return None
    if isinstance(value, float) and pd.isna(value):
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    ts = pd.to_datetime(value, dayfirst=True, errors="coerce")
    if pd.isna(ts):
        return None
    if ts.year == 1900:
        return None
    return ts.strftime("%d/%m/%Y")


def parse_metadata_dates(series: pd.Series) -> pd.Series:
    """Parse a column to timezone-naive timestamps, dropping sentinel 1900 dates."""
    parsed = pd.to_datetime(series, dayfirst=True, errors="coerce")
    if hasattr(parsed.dtype, "tz") and parsed.dt.tz is not None:
        parsed = parsed.dt.tz_localize(None)
    return parsed[parsed.notna() & (parsed.dt.year != 1900)]


def date_range_columns_for_report(
    report_key: str | None,
) -> DateRangeColumns | None:
    """
    Return ordered normalized date columns for a report key.

    None means the report has no date range columns (skip extraction).
    """
    key = str(report_key or "").strip().upper() or None
    if not key:
        from_cols, to_cols = GLOBAL_DATE_COLUMN_FALLBACK
        return DateRangeColumns(from_cols, to_cols)
    if key not in REPORT_DATE_COLUMNS:
        from_cols, to_cols = GLOBAL_DATE_COLUMN_FALLBACK
        return DateRangeColumns(from_cols, to_cols)
    mapped = REPORT_DATE_COLUMNS[key]
    if mapped is None:
        return None
    from_cols, to_cols = mapped
    return DateRangeColumns(from_cols, to_cols)


def date_range_columns_for_path(
    filename: str,
    report_no_hint: str | None = None,
) -> DateRangeColumns | None:
    """Date columns to use for one extracted file, or None to skip."""
    report_key = detect_report_key(filename, report_no_hint)
    return date_range_columns_for_report(report_key)
