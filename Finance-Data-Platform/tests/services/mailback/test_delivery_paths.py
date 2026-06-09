"""Tests for deterministic delivery paths."""

from __future__ import annotations

from services.mailback.gmail.downloadables import DownloadableSpec
from services.mailback.storage.delivery_paths import (
    meta_json_rel_for_zip,
    relative_zip_path,
    s3_key_for_rel,
)


def test_relative_zip_path() -> None:
    spec = DownloadableSpec(
        file_key="k1",
        source_name="report.zip",
        kind="attachment",
        attachment_id="att1",
    )
    rel = relative_zip_path("CAMS", "abc123456789", spec)
    assert rel == "CAMS/abc12345_report.zip"


def test_relative_zip_path_link_adds_zip_suffix() -> None:
    spec = DownloadableSpec(
        file_key="k1",
        source_name="click_here_report",
        kind="link",
        link_url="https://scdelivery.kfintech.com/c/?u=x",
    )
    rel = relative_zip_path("KFINTECH", "19e52644d93167dc", spec)
    assert rel == "KFINTECH/19e52644_click_here_report.zip"


def test_meta_json_rel_for_zip() -> None:
    assert meta_json_rel_for_zip("CAMS/a.zip") == "CAMS/a.zip.meta.json"


def test_s3_key_for_rel(monkeypatch) -> None:
    monkeypatch.setattr(
        "services.mailback.storage.delivery_paths.S3_REPORTS_PREFIX",
        "delivered_reports/",
    )
    assert s3_key_for_rel("CAMS/a.zip") == "delivered_reports/CAMS/a.zip"
