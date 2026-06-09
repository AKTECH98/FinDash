"""Extract broker/agent code from extracted CAMS DBF and KFintech CSV files."""

from __future__ import annotations

import logging
from collections import Counter
from pathlib import Path

import pandas as pd

from services.mailback.storage.dbf_io import read_dbf
from services.mailback.storage.preprocess_common import is_blank, normalize_col_names
from services.mailback.storage.broker_code_registry import (
    columns_for_path,
    looks_like_broker_code,
)

logger = logging.getLogger(__name__)

_MAX_SAMPLE_ROWS = 500


def _broker_values_from_frame(
    df: pd.DataFrame,
    columns: tuple[str, ...],
) -> list[str]:
    if df.empty or not columns:
        return []
    frame = normalize_col_names(df)
    for column in columns:
        if column not in frame.columns:
            continue
        values: list[str] = []
        for value in frame[column].head(_MAX_SAMPLE_ROWS):
            if is_blank(value):
                continue
            text = str(value).strip()
            if looks_like_broker_code(text):
                values.append(text)
        if values:
            return values
    return []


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
) -> list[str]:
    columns = columns_for_path(path.name, report_no_hint)
    if columns is None:
        return []
    try:
        df = _read_csv_sample(path)
    except OSError:
        logger.debug("Failed to read CSV %s", path, exc_info=True)
        return []
    return _broker_values_from_frame(df, columns)


def _collect_from_dbf(
    path: Path,
    *,
    report_no_hint: str | None,
) -> list[str]:
    columns = columns_for_path(path.name, report_no_hint)
    if columns is None:
        return []
    try:
        df = read_dbf(path)
    except OSError:
        logger.debug("Failed to read DBF %s", path, exc_info=True)
        return []
    if len(df) > _MAX_SAMPLE_ROWS:
        df = df.head(_MAX_SAMPLE_ROWS)
    return _broker_values_from_frame(df, columns)


def _pick_canonical(values: list[str]) -> str | None:
    if not values:
        return None
    counts = Counter(values)
    top_count = counts.most_common(1)[0][1]
    candidates = sorted(code for code, count in counts.items() if count == top_count)
    if len(counts) > 1:
        logger.warning(
            "Conflicting broker codes %s; using %s",
            dict(counts),
            candidates[0],
        )
    return candidates[0]


def extract_broker_code_from_paths(
    paths: list[str],
    *,
    report_no_hint: str | None = None,
) -> str | None:
    """Return the canonical broker/agent code from extracted report file paths."""
    collected: list[str] = []
    for raw in paths:
        path = Path(raw)
        if not path.is_file():
            continue
        suffix = path.suffix.lower()
        if suffix == ".csv":
            collected.extend(
                _collect_from_csv(path, report_no_hint=report_no_hint),
            )
        elif suffix == ".dbf":
            collected.extend(
                _collect_from_dbf(path, report_no_hint=report_no_hint),
            )
    return _pick_canonical(collected)
