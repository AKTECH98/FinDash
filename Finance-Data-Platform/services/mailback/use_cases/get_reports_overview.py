"""Local reports.db reads — delegates to dashboard_queries."""

from __future__ import annotations

import pandas as pd

from services.mailback.config import FILE_ORIGIN_CAMS, FILE_ORIGIN_KFINTECH
from services.mailback.queries.dashboard_queries import (
    ReportFilters,
    get_recent_reports,
    get_report_no_counts as _get_report_no_counts,
)
from services.mailback.storage import status as dl_status


def load_reports_dataframe() -> pd.DataFrame:
    """All non-deleted report rows from SQLite (unbounded, for cache parity)."""
    return get_recent_reports(ReportFilters(), limit=None)


def reports_with_data(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty or "download_status" not in df.columns:
        return df
    return df[df["download_status"] != dl_status.NO_CONTENT].copy()


def reports_for_origin(df: pd.DataFrame, origin: str) -> pd.DataFrame:
    if df.empty:
        return df
    if "file_origin" not in df.columns:
        return df if origin == FILE_ORIGIN_CAMS else df.iloc[0:0]
    col = df["file_origin"].fillna("").astype(str).str.strip().str.upper()
    if origin == FILE_ORIGIN_CAMS:
        return df[col.isin(("", FILE_ORIGIN_CAMS))]
    return df[col == origin.upper()]


def report_no_counts_filtered(filters: ReportFilters | None = None) -> pd.DataFrame:
    """SQL-backed report mix (preferred for dashboard)."""
    return _get_report_no_counts(filters)
