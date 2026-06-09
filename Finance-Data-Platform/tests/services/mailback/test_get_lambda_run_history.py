"""Tests for Lambda run history use-case helpers."""

from __future__ import annotations

import pandas as pd

from services.mailback.config import FILE_ORIGIN_CAMS, FILE_ORIGIN_KFINTECH
from services.mailback.use_cases.get_lambda_run_history import (
    apply_registrar_filter,
    filter_to_run,
)


def test_filter_to_run_slices_dataframes() -> None:
    runs_df = pd.DataFrame(
        [
            {"run_file": "a.json", "gmail_fetched": 1},
            {"run_file": "b.json", "gmail_fetched": 2},
        ]
    )
    emails_df = pd.DataFrame(
        [
            {"run_file": "a.json", "message_id": "m1", "registrar": FILE_ORIGIN_CAMS},
            {"run_file": "b.json", "message_id": "m2", "registrar": FILE_ORIGIN_KFINTECH},
        ]
    )
    files_df = pd.DataFrame(
        [
            {"run_file": "a.json", "message_id": "m1", "s3_key": "k1"},
            {"run_file": "b.json", "message_id": "m2", "s3_key": "k2"},
        ]
    )

    fr, fe, ff = filter_to_run(runs_df, emails_df, files_df, "a.json")
    assert len(fr) == 1
    assert fr.iloc[0]["run_file"] == "a.json"
    assert list(fe["message_id"]) == ["m1"]
    assert list(ff["message_id"]) == ["m1"]


def test_apply_registrar_filter_empty_returns_all() -> None:
    emails_df = pd.DataFrame(
        [
            {"run_file": "a.json", "registrar": FILE_ORIGIN_CAMS},
            {"run_file": "a.json", "registrar": FILE_ORIGIN_KFINTECH},
        ]
    )
    files_df = pd.DataFrame(
        [
            {"run_file": "a.json", "registrar": FILE_ORIGIN_CAMS},
            {"run_file": "a.json", "registrar": FILE_ORIGIN_KFINTECH},
        ]
    )
    fe, ff = apply_registrar_filter(emails_df, files_df, [])
    assert len(fe) == 2
    assert len(ff) == 2


def test_apply_registrar_filter_cams_only() -> None:
    emails_df = pd.DataFrame(
        [
            {"run_file": "a.json", "registrar": FILE_ORIGIN_CAMS},
            {"run_file": "a.json", "registrar": FILE_ORIGIN_KFINTECH},
        ]
    )
    files_df = pd.DataFrame(
        [
            {"run_file": "a.json", "registrar": FILE_ORIGIN_CAMS},
            {"run_file": "a.json", "registrar": FILE_ORIGIN_KFINTECH},
        ]
    )
    fe, ff = apply_registrar_filter(emails_df, files_df, [FILE_ORIGIN_CAMS])
    assert len(fe) == 1
    assert fe.iloc[0]["registrar"] == FILE_ORIGIN_CAMS
