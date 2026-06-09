"""Tests for from_date / to_date extraction from report files."""

from __future__ import annotations

from unittest.mock import patch

import pandas as pd

from services.mailback.storage.report_date_extract import extract_date_range_from_paths


def test_extract_wbr2_traddate_range(tmp_path) -> None:
    dbf_path = tmp_path / "sampleR2.dbf"
    dbf_path.write_bytes(b"")
    frame = pd.DataFrame(
        {
            "TRADDATE": ["14/05/2026", "18/05/2026", "15/05/2026"],
            "REP_DATE": ["17/05/2026", "17/05/2026", "17/05/2026"],
        }
    )

    with patch(
        "services.mailback.storage.report_date_extract.read_dbf",
        return_value=frame,
    ):
        from_date, to_date = extract_date_range_from_paths([str(dbf_path)])

    assert from_date == "14/05/2026"
    assert to_date == "18/05/2026"


def test_extract_wbr9_rep_date_single_day(tmp_path) -> None:
    dbf_path = tmp_path / "sampleR9.dbf"
    dbf_path.write_bytes(b"")
    frame = pd.DataFrame({"REP_DATE": ["17/05/2026", "17/05/2026"]})

    with patch(
        "services.mailback.storage.report_date_extract.read_dbf",
        return_value=frame,
    ):
        from_date, to_date = extract_date_range_from_paths([str(dbf_path)])

    assert from_date == "17/05/2026"
    assert to_date == "17/05/2026"


def test_extract_mfsd203_report_date_and_to_date(tmp_path) -> None:
    csv_path = tmp_path / "MFSD203_WBCUM_sample.csv"
    csv_path.write_text(
        "Report Date,To Date,Folio Number\n"
        "19/05/2026,30/05/2026,F1\n"
        "20/05/2026,30/05/2026,F2\n",
        encoding="utf-8",
    )
    from_date, to_date = extract_date_range_from_paths([str(csv_path)])
    assert from_date == "19/05/2026"
    assert to_date == "30/05/2026"


def test_extract_wbr39_skipped(tmp_path) -> None:
    dbf_path = tmp_path / "sampleR39.dbf"
    dbf_path.write_bytes(b"")
    frame = pd.DataFrame({"START_DATE": ["1996-01-05", "2026-02-09"]})

    with patch(
        "services.mailback.storage.report_date_extract.read_dbf",
        return_value=frame,
    ):
        from_date, to_date = extract_date_range_from_paths([str(dbf_path)])

    assert from_date is None
    assert to_date is None


def test_extract_skips_1900_sentinel(tmp_path) -> None:
    csv_path = tmp_path / "MFSD203_WBCUM_sample.csv"
    csv_path.write_text(
        "Report Date,To Date,Folio Number\n"
        "01/01/1900,03/06/2026,F1\n"
        "03/06/2026,03/06/2026,F2\n",
        encoding="utf-8",
    )
    from_date, to_date = extract_date_range_from_paths([str(csv_path)])
    assert from_date == "03/06/2026"
    assert to_date == "03/06/2026"
