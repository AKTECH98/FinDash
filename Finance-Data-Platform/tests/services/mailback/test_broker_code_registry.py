"""Tests for per-report broker column registry."""

from __future__ import annotations

import pytest

from services.mailback.storage.broker_code_registry import (
    REPORT_BROKER_COLUMNS,
    broker_columns_for_report,
    detect_report_key,
    looks_like_broker_code,
    report_key_from_filename,
)
from services.mailback.storage.metadata_normalize import report_no_from_cams_filename


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("17052026064236_211878130R9.dbf", "WBR9"),
        ("19052026150222_212072414R22.dbf", "WBR22"),
        ("16052026112448_211799388R39.dbf", "WBR39"),
    ],
)
def test_report_no_from_cams_filename(filename: str, expected: str) -> None:
    assert report_no_from_cams_filename(filename) == expected


def test_report_key_from_filename_kfintech_prefix() -> None:
    assert report_key_from_filename("MFSD203_WBCUM12587867.csv") == "MFSD203"


def test_report_key_from_filename_um_subscription() -> None:
    assert report_key_from_filename("0556053228766UM2804182067.csv") == "MFSD310"


def test_detect_report_key_prefers_db_hint() -> None:
    assert detect_report_key("unknown.csv", "MFSD310") == "MFSD310"


def test_broker_columns_for_report_wbr22() -> None:
    assert broker_columns_for_report("WBR22") == ("brok_dlr_c",)


def test_broker_columns_for_report_wbr39_is_none() -> None:
    assert broker_columns_for_report("WBR39") is None


def test_broker_columns_unknown_uses_fallback() -> None:
    cols = broker_columns_for_report("MFSD999")
    assert "agent_code" in cols
    assert "brok_dlr_c" in cols


def test_looks_like_broker_code() -> None:
    assert looks_like_broker_code("ARN-358624")
    assert looks_like_broker_code("  arn-123  ")
    assert not looks_like_broker_code("E489816")
    assert not looks_like_broker_code("")


def test_registry_covers_known_cams_reports() -> None:
    for key in ("WBR2", "WBR4", "WBR9", "WBR22", "WBR39", "WBR49"):
        assert key in REPORT_BROKER_COLUMNS
