"""Extract from_date / to_date range from extracted CAMS DBF and KFintech CSV files."""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

from services.mailback.storage.dbf_io import read_dbf
from services.mailback.storage.preprocess_common import normalize_col_names
from services.mailback.storage.report_date_registry import (
    DateRangeColumns,
    date_range_columns_for_path,
    format_metadata_date,
    parse_metadata_dates,
)

logger = logging.getLogger(__name__)

_MAX_SAMPLE_ROWS = 500


def _min_date_from_columns(frame: pd.DataFrame, columns: tuple[str, ...]) -> pd.Timestamp | None:
    mins: list[pd.Timestamp] = []
    for column in columns:
        if column not in frame.columns:
            continue
        parsed = parse_metadata_dates(frame[column].head(_MAX_SAMPLE_ROWS))
        if parsed.empty:
            continue
        mins.append(parsed.min())
    if not mins:
        return None
    return min(mins)


def _max_date_from_columns(frame: pd.DataFrame, columns: tuple[str, ...]) -> pd.Timestamp | None:
    maxes: list[pd.Timestamp] = []
    for column in columns:
        if column not in frame.columns:
            continue
        parsed = parse_metadata_dates(frame[column].head(_MAX_SAMPLE_ROWS))
        if parsed.empty:
            continue
        maxes.append(parsed.max())
    if not maxes:
        return None
    return max(maxes)


def _date_range_from_frame(
    df: pd.DataFrame,
    columns: DateRangeColumns,
) -> tuple[pd.Timestamp | None, pd.Timestamp | None]:
    if df.empty:
        return None, None
    frame = normalize_col_names(df)
    from_ts = _min_date_from_columns(frame, columns.from_columns)
    to_ts = _max_date_from_columns(frame, columns.to_columns)
    return from_ts, to_ts


def _read_csv_sample(path: Path) -> pd.DataFrame:
    read_kw = {"dtype": str, "keep_default_na": False, "na_values": [""]}
    try:
        return pd.read_csv(path, encoding="utf-8", nrows=_MAX_SAMPLE_ROWS, **read_kw)
    except UnicodeDecodeError:
        return pd.read_csv(path, encoding="latin-1", nrows=_MAX_SAMPLE_ROWS, **read_kw)


def _collect_from_csv(
    path: Path,
    *,
    report_no_hint: str | None,
) -> tuple[pd.Timestamp | None, pd.Timestamp | None]:
    columns = date_range_columns_for_path(path.name, report_no_hint)
    if columns is None:
        return None, None
    try:
        df = _read_csv_sample(path)
    except OSError:
        logger.debug("Failed to read CSV %s", path, exc_info=True)
        return None, None
    return _date_range_from_frame(df, columns)


def _collect_from_dbf(
    path: Path,
    *,
    report_no_hint: str | None,
) -> tuple[pd.Timestamp | None, pd.Timestamp | None]:
    columns = date_range_columns_for_path(path.name, report_no_hint)
    if columns is None:
        return None, None
    try:
        df = read_dbf(path)
    except OSError:
        logger.debug("Failed to read DBF %s", path, exc_info=True)
        return None, None
    if len(df) > _MAX_SAMPLE_ROWS:
        df = df.head(_MAX_SAMPLE_ROWS)
    return _date_range_from_frame(df, columns)


def _merge_ranges(
    ranges: list[tuple[pd.Timestamp | None, pd.Timestamp | None]],
) -> tuple[pd.Timestamp | None, pd.Timestamp | None]:
    from_dates = [start for start, _ in ranges if start is not None]
    to_dates = [end for _, end in ranges if end is not None]
    from_ts = min(from_dates) if from_dates else None
    to_ts = max(to_dates) if to_dates else None
    return from_ts, to_ts


def extract_date_range_from_paths(
    paths: list[str],
    *,
    report_no_hint: str | None = None,
) -> tuple[str | None, str | None]:
    """Return (from_date, to_date) as DD/MM/YYYY strings from extracted report paths."""
    collected: list[tuple[pd.Timestamp | None, pd.Timestamp | None]] = []
    for raw in paths:
        path = Path(raw)
        if not path.is_file():
            continue
        suffix = path.suffix.lower()
        if suffix == ".csv":
            collected.append(_collect_from_csv(path, report_no_hint=report_no_hint))
        elif suffix == ".dbf":
            collected.append(_collect_from_dbf(path, report_no_hint=report_no_hint))

    from_ts, to_ts = _merge_ranges(collected)
    from_date = format_metadata_date(from_ts)
    to_date = format_metadata_date(to_ts)
    return from_date, to_date
