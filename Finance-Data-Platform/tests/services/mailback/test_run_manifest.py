"""Tests for RunManifest parsing and RunSummary bridge."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from services.mailback.aws.run_summary import EmailRunRow, FileRunRow, RunSummary
from services.mailback.manifest.dashboard_store import load_manifest_file
from services.mailback.models.run_manifest import (
    RunManifest,
    load_run_manifest,
    load_run_manifest_with_raw,
    manifest_from_dict,
    manifest_to_dict,
    manifest_to_run_summary,
    run_summary_to_manifest,
)


def _legacy_summary_dict() -> dict:
    return RunSummary(
        gmail_fetched=5,
        emails_with_files=2,
        files_matched=3,
        downloaded_new=1,
        skipped_s3=1,
        failed=0,
        started_at="2026-05-24T04:53:00Z",
        finished_at="2026-05-24T04:53:15Z",
        search_window="2026/05/24",
        emails=[
            EmailRunRow(
                message_id="msg-1",
                subject="CAMS",
                mail_received_at="2026-05-24T04:00:00Z",
                eligible=True,
                reason="has_downloadable",
            ),
        ],
        files=[
            FileRunRow(
                message_id="msg-1",
                subject="CAMS",
                source_name="r.zip",
                s3_key="delivered_reports/CAMS/x.zip",
                outcome="downloaded",
            ),
        ],
    ).to_dict()


def test_legacy_manifest_mapping() -> None:
    data = _legacy_summary_dict()
    manifest = manifest_from_dict(data, run_id="20260524T045315Z", run_file="20260524T045315Z.json")
    assert manifest.total_scanned == 5
    assert manifest.total_downloaded == 1
    assert manifest.total_skipped == 1
    assert manifest.total_failed == 0
    assert manifest.status == "success"
    assert manifest.skip_reasons.get("has_downloadable") == 1

    summary = manifest_to_run_summary(manifest, data)
    assert summary.gmail_fetched == 5
    assert summary.downloaded_new == 1
    assert len(summary.emails) == 1
    assert summary.files[0].outcome == "downloaded"


def test_new_style_manifest_fields() -> None:
    data = {
        "run_id": "run-abc",
        "source": "lambda",
        "status": "success",
        "total_scanned": 10,
        "total_downloaded": 4,
        "total_skipped": 2,
        "total_failed": 1,
        "started_at": "2026-01-01T00:00:00Z",
        "finished_at": "2026-01-01T00:05:00Z",
        "skip_reasons": {"no_content": 3},
    }
    manifest = manifest_from_dict(data, run_id="fallback")
    assert manifest.run_id == "run-abc"
    assert manifest.total_scanned == 10
    assert manifest.skip_reasons == {"no_content": 3}


def test_failed_manifest_parsing() -> None:
    data = {
        "run_id": "failed-run",
        "source": "lambda",
        "status": "failed",
        "error_type": "RuntimeError",
        "error_message": "Gmail API unavailable",
        "failed_at": "2026-01-02T01:00:00Z",
    }
    manifest = manifest_from_dict(data, run_id="failed-run")
    assert manifest.status == "failed"
    assert manifest.error_type == "RuntimeError"
    assert manifest.error_message == "Gmail API unavailable"
    assert manifest.finished_at == "2026-01-02T01:00:00Z"


def test_minimal_manifest_defaults() -> None:
    manifest = manifest_from_dict({}, run_id="minimal")
    assert manifest.run_id == "minimal"
    assert manifest.source == "lambda"
    assert manifest.status == "pending"
    assert manifest.total_scanned == 0


def test_manifest_to_dict_round_trip() -> None:
    manifest = manifest_from_dict(_legacy_summary_dict(), run_id="run-1")
    restored = manifest_from_dict(manifest_to_dict(manifest), run_id="run-1")
    assert restored.total_scanned == manifest.total_scanned
    assert restored.total_downloaded == manifest.total_downloaded
    assert restored.status == manifest.status


def test_load_run_manifest_from_file(tmp_path: Path) -> None:
    path = tmp_path / "20260524T045315Z.json"
    path.write_text(json.dumps(_legacy_summary_dict()), encoding="utf-8")
    loaded = load_run_manifest_with_raw(path)
    assert loaded is not None
    manifest, raw = loaded
    assert manifest.run_id == "20260524T045315Z"
    summary = manifest_to_run_summary(manifest, raw)
    assert summary.gmail_fetched == 5


def test_load_manifest_file_via_dashboard_store(tmp_path: Path) -> None:
    path = tmp_path / "run.json"
    path.write_text(json.dumps(_legacy_summary_dict()), encoding="utf-8")
    summary = load_manifest_file(path)
    assert summary is not None
    assert summary.downloaded_new == 1


def test_malformed_manifest_returns_none(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text("not json", encoding="utf-8")
    assert load_run_manifest(path) is None
    assert load_manifest_file(path) is None


def test_run_summary_to_manifest() -> None:
    summary = RunSummary(gmail_fetched=3, downloaded_new=2, finished_at="2026-05-01T00:00:00Z")
    manifest = run_summary_to_manifest(summary, run_id="from-summary")
    assert manifest.total_scanned == 3
    assert manifest.total_downloaded == 2
    assert manifest.status == "success"


def test_successful_manifest_full_payload_from_file(tmp_path: Path) -> None:
    payload = {
        "run_id": "20260525T120000Z",
        "source": "lambda",
        "status": "success",
        "total_scanned": 8,
        "total_downloaded": 3,
        "total_skipped": 1,
        "total_failed": 0,
        "started_at": "2026-05-25T12:00:00Z",
        "finished_at": "2026-05-25T12:05:00Z",
        "search_window": "2026-05-25",
        "skip_reasons": {"has_downloadable": 2, "no_content": 1},
        "emails": [
            {
                "message_id": "m1",
                "subject": "Report A",
                "mail_received_at": "2026-05-25T11:00:00Z",
                "eligible": True,
                "reason": "has_downloadable",
                "downloaded_new": 1,
            }
        ],
        "files": [
            {
                "message_id": "m1",
                "subject": "Report A",
                "source_name": "a.zip",
                "s3_key": "delivered_reports/CAMS/a.zip",
                "outcome": "downloaded",
            }
        ],
    }
    path = tmp_path / "20260525T120000Z.json"
    path.write_text(json.dumps(payload), encoding="utf-8")

    loaded = load_run_manifest_with_raw(path)
    assert loaded is not None
    manifest, raw = loaded
    assert manifest.run_id == "20260525T120000Z"
    assert manifest.source == "lambda"
    assert manifest.status == "success"
    assert manifest.total_scanned == 8
    assert manifest.total_downloaded == 3
    assert manifest.skip_reasons == {"has_downloadable": 2, "no_content": 1}

    summary = manifest_to_run_summary(manifest, raw)
    assert summary.gmail_fetched == 8
    assert summary.downloaded_new == 3
    assert len(summary.emails) == 1
    assert len(summary.files) == 1
    assert summary.files[0].s3_key.endswith("a.zip")


def test_empty_manifest_file_returns_none(tmp_path: Path) -> None:
    empty_path = tmp_path / "empty.json"
    empty_path.write_text("", encoding="utf-8")
    assert load_run_manifest(empty_path) is None
    assert load_manifest_file(empty_path) is None


def test_minimal_object_manifest_loads(tmp_path: Path) -> None:
    path = tmp_path / "minimal.json"
    path.write_text("{}", encoding="utf-8")
    loaded = load_run_manifest(path)
    assert loaded is not None
    assert loaded.run_id == "minimal"
    assert loaded.status == "pending"


def test_non_object_json_returns_none(tmp_path: Path) -> None:
    array_path = tmp_path / "array.json"
    array_path.write_text("[]", encoding="utf-8")
    assert load_run_manifest(array_path) is None

    string_path = tmp_path / "string.json"
    string_path.write_text('"hello"', encoding="utf-8")
    assert load_run_manifest(string_path) is None
    assert load_manifest_file(string_path) is None
