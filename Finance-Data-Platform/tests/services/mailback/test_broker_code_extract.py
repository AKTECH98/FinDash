"""Tests for broker/agent code extraction from report files."""

from __future__ import annotations

from unittest.mock import patch

import pandas as pd
import pytest

from services.mailback.storage.broker_code_extract import extract_broker_code_from_paths


def test_extract_broker_code_from_kfintech_csv(tmp_path) -> None:
    csv_path = tmp_path / "MFSD201_sample.csv"
    csv_path.write_text(
        "Agent Code,Folio Number,Investor Name\n"
        "ARN-358624,F123,Alice\n"
        "ARN-358624,F124,Bob\n",
        encoding="utf-8",
    )
    assert extract_broker_code_from_paths([str(csv_path)]) == "ARN-358624"


def test_extract_broker_code_picks_mode_on_conflict(tmp_path, caplog) -> None:
    csv_path = tmp_path / "unknown_layout.csv"
    csv_path.write_text(
        "broker_code,Folio Number\n"
        "ARN-111,F1\n"
        "ARN-222,F2\n"
        "ARN-111,F3\n",
        encoding="utf-8",
    )
    with caplog.at_level("WARNING"):
        code = extract_broker_code_from_paths([str(csv_path)])
    assert code == "ARN-111"


def test_extract_broker_code_from_dbf(tmp_path) -> None:
    dbf_path = tmp_path / "sampleR9.dbf"
    dbf_path.write_bytes(b"")
    frame = pd.DataFrame({"BROKER_COD": ["ARN-777", "ARN-777"]})

    with patch(
        "services.mailback.storage.broker_code_extract.read_dbf",
        return_value=frame,
    ):
        assert extract_broker_code_from_paths([str(dbf_path)]) == "ARN-777"


def test_extract_broker_code_wbr22_brok_dlr_c(tmp_path) -> None:
    dbf_path = tmp_path / "sampleR22.dbf"
    dbf_path.write_bytes(b"")
    frame = pd.DataFrame({"BROK_DLR_C": ["ARN-358624", "ARN-358624"]})

    with patch(
        "services.mailback.storage.broker_code_extract.read_dbf",
        return_value=frame,
    ):
        assert extract_broker_code_from_paths([str(dbf_path)]) == "ARN-358624"


def test_extract_broker_code_mfsd203_prefers_agent_code_over_empty_broker_code(
    tmp_path,
) -> None:
    csv_path = tmp_path / "MFSD203_WBCUM_sample.csv"
    csv_path.write_text(
        "Agent Code,Broker Code,Folio Number\n"
        "ARN-358624,,F123\n"
        "ARN-358624,,F124\n",
        encoding="utf-8",
    )
    assert extract_broker_code_from_paths([str(csv_path)]) == "ARN-358624"


def test_extract_broker_code_mfsd203_ignores_not_provided_in_broker_code(
    tmp_path,
) -> None:
    csv_path = tmp_path / "MFSD203_WBCUM_sample.csv"
    csv_path.write_text(
        "Agent Code,Broker Code,Folio Number\n"
        "ARN-261854,NOT PROVIDED,F123\n"
        "ARN-261854,,F124\n",
        encoding="utf-8",
    )
    assert extract_broker_code_from_paths([str(csv_path)]) == "ARN-261854"


def test_extract_broker_code_mfsd310_um_subscription_uses_agent_code(
    tmp_path,
) -> None:
    csv_path = tmp_path / "0556053228766UM2804182067.csv"
    csv_path.write_text(
        "Agent Code,Broker Code,Folio Number\n"
        "ARN-358624,NOT PROVIDED,F123\n",
        encoding="utf-8",
    )
    assert (
        extract_broker_code_from_paths([str(csv_path)], report_no_hint="MFSD310")
        == "ARN-358624"
    )


def test_extract_broker_code_mfsd313_agentcode_header(tmp_path) -> None:
    csv_path = tmp_path / "MFSD313_WSREG_sample.csv"
    csv_path.write_text(
        "Zone,AgentCode,Folio\n"
        "Z1,ARN-358624,F1\n"
        "Z1,ARN-358624,F2\n",
        encoding="utf-8",
    )
    assert extract_broker_code_from_paths([str(csv_path)]) == "ARN-358624"


def test_extract_broker_code_wbr39_skipped(tmp_path) -> None:
    dbf_path = tmp_path / "sampleR39.dbf"
    dbf_path.write_bytes(b"")
    frame = pd.DataFrame({"AMC_CODE": ["K"], "SCH_CODE": ["03G"]})

    with patch(
        "services.mailback.storage.broker_code_extract.read_dbf",
        return_value=frame,
    ):
        assert extract_broker_code_from_paths([str(dbf_path)]) is None


def test_extract_broker_code_returns_none_when_missing(tmp_path) -> None:
    csv_path = tmp_path / "scheme.csv"
    csv_path.write_text("AMC_CODE,SCH_CODE\nK,K03G\n", encoding="utf-8")
    assert extract_broker_code_from_paths([str(csv_path)]) is None


def test_extract_broker_code_uses_report_no_hint(tmp_path) -> None:
    csv_path = tmp_path / "0556053228766UM2804182067.csv"
    csv_path.write_text(
        "Agent Code,Broker Code,Folio Number\n"
        "ARN-358624,,F123\n",
        encoding="utf-8",
    )
    assert (
        extract_broker_code_from_paths([str(csv_path)], report_no_hint="MFSD310")
        == "ARN-358624"
    )
