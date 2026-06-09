"""Tests for failed run manifests and stable run IDs."""

from __future__ import annotations

import json
import re
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from services.mailback.aws.run_summary import RunSummary, save_failed_manifest_to_s3, save_to_s3
from services.mailback.manifest.dashboard_store import load_runs_directory
from services.mailback.models.run_manifest import (
    build_failed_manifest,
    generate_run_id,
    load_run_manifest,
    persist_failed_local_manifest,
)


def test_generate_run_id_format() -> None:
    run_id = generate_run_id("2026-05-25T12:00:00Z")
    assert re.fullmatch(r"\d{8}T\d{6}Z", run_id)


def test_build_failed_manifest_local_write(tmp_path, monkeypatch) -> None:
    runs_dir = tmp_path / "_runs"
    runs_dir.mkdir()
    monkeypatch.setattr(
        "services.mailback.aws.run_summary.local_runs_dir",
        lambda: runs_dir,
    )

    manifest = build_failed_manifest(
        run_id="20260525T120000Z",
        source="local",
        started_at="2026-05-25T12:00:00Z",
        failed_at="2026-05-25T12:01:00Z",
        error=RuntimeError("sync broke"),
        stage="Extract ZIPs",
    )
    path = persist_failed_local_manifest(manifest)
    assert path.is_file()

    loaded = load_run_manifest(path)
    assert loaded is not None
    assert loaded.status == "failed"
    assert loaded.error_type == "RuntimeError"
    assert loaded.stage == "Extract ZIPs"


def test_load_runs_directory_includes_failed_status(tmp_path, monkeypatch) -> None:
    runs_dir = tmp_path / "_runs"
    runs_dir.mkdir()
    failed_payload = {
        "run_id": "failed001",
        "source": "lambda",
        "status": "failed",
        "started_at": "2026-05-25T10:00:00Z",
        "failed_at": "2026-05-25T10:01:00Z",
        "error_type": "RuntimeError",
        "error_message": "boom",
        "stage": "gmail_process",
        "emails": [],
        "files": [],
    }
    (runs_dir / "failed001.json").write_text(
        json.dumps(failed_payload),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        "services.mailback.manifest.dashboard_store.local_runs_dir",
        lambda: runs_dir,
    )

    runs_df, _emails_df, _files_df = load_runs_directory(runs_dir)
    assert len(runs_df) == 1
    assert runs_df.iloc[0]["run_status"] == "failed"
    assert runs_df.iloc[0]["error_message"] == "boom"
    assert runs_df.iloc[0]["stage"] == "gmail_process"


def test_save_to_s3_with_explicit_run_id(bucket_env) -> None:
    run_id = "20260525T120000Z"
    summary = RunSummary(
        finished_at="2026-05-25T12:05:00Z",
        gmail_fetched=2,
        downloaded_new=1,
    )
    mock_s3 = MagicMock()
    with patch("services.mailback.aws.run_summary.boto3.client", return_value=mock_s3):
        key = save_to_s3(summary, run_id=run_id, started_at="2026-05-25T12:00:00Z")

    assert key.endswith(f"{run_id}.json")
    body = mock_s3.put_object.call_args.kwargs["Body"].decode("utf-8")
    payload = json.loads(body)
    assert payload["run_id"] == run_id
    assert payload["status"] == "success"
    assert payload["started_at"] == "2026-05-25T12:00:00Z"
    assert payload["gmail_fetched"] == 2


def test_save_failed_manifest_to_s3(bucket_env) -> None:
    manifest = build_failed_manifest(
        run_id="20260525T130000Z",
        source="lambda",
        started_at="2026-05-25T13:00:00Z",
        failed_at="2026-05-25T13:00:10Z",
        error=ValueError("bad creds"),
        stage="gmail_process",
    )
    mock_s3 = MagicMock()
    with patch("services.mailback.aws.run_summary.boto3.client", return_value=mock_s3):
        key = save_failed_manifest_to_s3(manifest)

    assert key is not None
    assert key.endswith("20260525T130000Z.json")
    body = json.loads(mock_s3.put_object.call_args.kwargs["Body"].decode("utf-8"))
    assert body["status"] == "failed"
    assert body["error_message"] == "bad creds"
    assert body["emails"] == []
    assert body["files"] == []


@pytest.fixture
def bucket_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("services.mailback.aws.run_summary.S3_BUCKET_NAME", "test-bucket")
    monkeypatch.setattr(
        "services.mailback.aws.run_summary.S3_REPORTS_PREFIX",
        "delivered_reports/",
    )
    monkeypatch.setattr("services.mailback.aws.run_summary.S3_RUNS_PREFIX", "_runs/")
