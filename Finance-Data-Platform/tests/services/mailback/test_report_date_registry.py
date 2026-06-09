"""Tests for per-report date column registry."""

from __future__ import annotations

import pandas as pd
import pytest

from services.mailback.storage.report_date_registry import (
    REPORT_DATE_COLUMNS,
    date_range_columns_for_report,
    format_metadata_date,
    parse_metadata_dates,
)


def test_format_metadata_date_dd_mm_yyyy() -> None:
    assert format_metadata_date("19/05/2026") == "19/05/2026"
    assert format_metadata_date(pd.Timestamp("2026-05-19")) == "19/05/2026"


def test_format_metadata_date_skips_1900_sentinel() -> None:
    assert format_metadata_date("01/01/1900") is None


def test_parse_metadata_dates_drops_1900() -> None:
    series = pd.Series(["01/01/1900", "15/05/2026", ""])
    parsed = parse_metadata_dates(series)
    assert len(parsed) == 1
    assert parsed.iloc[0].day == 15


def test_date_range_columns_wbr2_uses_traddate() -> None:
    cols = date_range_columns_for_report("WBR2")
    assert cols is not None
    assert cols.from_columns == ("traddate",)
    assert cols.to_columns == ("traddate",)


def test_date_range_columns_wbr9_uses_rep_date() -> None:
    cols = date_range_columns_for_report("WBR9")
    assert cols is not None
    assert cols.from_columns == ("rep_date",)


def test_date_range_columns_mfsd203_uses_report_and_to_date() -> None:
    cols = date_range_columns_for_report("MFSD203")
    assert cols is not None
    assert cols.from_columns == ("report_date",)
    assert cols.to_columns == ("to_date",)


def test_date_range_columns_wbr39_is_none() -> None:
    assert date_range_columns_for_report("WBR39") is None


def test_registry_covers_known_reports() -> None:
    for key in ("WBR2", "WBR9", "MFSD203", "MFSD310", "WBR39"):
        assert key in REPORT_DATE_COLUMNS
