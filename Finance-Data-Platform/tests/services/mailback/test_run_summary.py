"""Tests for Lambda run summary manifest and local/S3 load."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from services.mailback.aws.run_summary import (
    EmailRunRow,
    FileRunRow,
    RunSummary,
    list_local_runs,
    save_to_s3,
    sync_runs_from_s3,
)


def test_run_summary_to_dict_round_trip() -> None:
    summary = RunSummary(
        gmail_fetched=10,
        emails_with_files=3,
        files_matched=4,
        downloaded_new=2,
        skipped_s3=1,
        failed=1,
        uploaded_zips=2,
        uploaded_sidecars=2,
        started_at="2025-05-22T02:30:00Z",
        finished_at="2025-05-22T02:35:00Z",
        search_window="2025/05/22",
        emails=[
            EmailRunRow(
                message_id="m1",
                subject="Test",
                mail_received_at="2025-05-22T01:00:00Z",
                eligible=True,
                reason="ok",
                files_queued=1,
                downloaded_new=1,
            )
        ],
        files=[
            FileRunRow(
                message_id="m1",
                subject="Test",
                source_name="r.zip",
                s3_key="delivered_reports/CAMS/x_r.zip",
                outcome="downloaded",
            )
        ],
    )
    restored = RunSummary.from_dict(summary.to_dict())
    assert restored.gmail_fetched == 10
    assert restored.downloaded_new == 2
    assert len(restored.emails) == 1
    assert restored.files[0].outcome == "downloaded"


def test_slim_manifest_omits_profile_when_file_outcome() -> None:
    downloaded = EmailRunRow(
        message_id="m1",
        subject="Downloaded mail",
        mail_received_at="2025-05-22T01:00:00Z",
        eligible=True,
        reason="kfintech_click_here",
        gmail_message_id="m1",
        sender="a@b.com",
        snippet="Hi",
        files_queued=1,
        downloaded_new=1,
    )
    no_file = EmailRunRow(
        message_id="m2",
        subject="No data",
        mail_received_at="2025-05-22T02:00:00Z",
        eligible=False,
        reason="no_content",
        sender="c@d.com",
        snippet="Empty",
    )
    summary = RunSummary(
        emails=[downloaded, no_file],
        files=[
            FileRunRow(
                message_id="m1",
                subject="Downloaded mail",
                source_name="r.zip",
                s3_key="delivered_reports/CAMS/x_r.zip",
                outcome="downloaded",
            )
        ],
    )
    manifest = summary.to_manifest_dict(slim=True)
    assert manifest["manifest_schema_version"] == 2
    assert "subject" not in manifest["emails"][0]
    assert manifest["emails"][1]["subject"] == "No data"
    assert "subject" not in manifest["files"][0]


def test_enrich_run_summary_from_sidecar(tmp_path: Path) -> None:
    from services.mailback.manifest.sidecar_enrich import enrich_run_summary
    from services.mailback.storage.zip_sidecar import write_sidecar

    download_root = tmp_path / "downloads"
    cams_dir = download_root / "CAMS"
    cams_dir.mkdir(parents=True)
    zip_path = cams_dir / "x_r.zip"
    zip_path.write_bytes(b"PK\x03\x04")
    write_sidecar(
        zip_path,
        {
            "version": 1,
            "message_id": "m1",
            "subject": "From sidecar",
            "mail_received_at": "2025-05-22T01:00:00Z",
            "gmail_sender": "donotreply@camsonline.com",
            "snippet": "Sidecar snippet",
        },
    )
    summary = RunSummary(
        emails=[
            EmailRunRow(
                message_id="m1",
                subject="",
                mail_received_at="",
                eligible=True,
                reason="kfintech_click_here",
                downloaded_new=1,
            )
        ],
        files=[
            FileRunRow(
                message_id="m1",
                source_name="r.zip",
                s3_key="delivered_reports/CAMS/x_r.zip",
                outcome="downloaded",
            )
        ],
    )
    enrich_run_summary(summary, download_dir=download_root)
    assert summary.emails[0].subject == "From sidecar"
    assert summary.emails[0].sender == "donotreply@camsonline.com"
    assert summary.files[0].subject == "From sidecar"


def test_email_run_row_includes_gmail_verification_fields() -> None:
    row = EmailRunRow(
        message_id="m1",
        subject="Test",
        mail_received_at="2025-05-22T01:00:00Z",
        eligible=True,
        reason="ok",
        gmail_message_id="m1",
        gmail_thread_id="thread-1",
        rfc822_message_id="<abc@example.com>",
        sender="donotreply@camsonline.com",
        snippet="Preview text",
    )
    payload = row.to_dict()
    assert payload["gmail_message_id"] == "m1"
    assert payload["gmail_thread_id"] == "thread-1"
    assert payload["rfc822_message_id"] == "<abc@example.com>"
    assert payload["sender"] == "donotreply@camsonline.com"
    assert payload["snippet"] == "Preview text"
    restored = RunSummary.from_dict({"emails": [payload]}).emails[0]
    assert restored.sender == "donotreply@camsonline.com"
    assert restored.snippet == "Preview text"


@pytest.fixture
def bucket_env(monkeypatch) -> None:
    monkeypatch.setattr("services.mailback.aws.run_summary.S3_BUCKET_NAME", "test-bucket")
    monkeypatch.setattr(
        "services.mailback.aws.run_summary.S3_REPORTS_PREFIX",
        "delivered_reports/",
    )
    monkeypatch.setattr("services.mailback.aws.run_summary.S3_RUNS_PREFIX", "_runs/")


def test_save_to_s3(bucket_env) -> None:
    summary = RunSummary(finished_at="2025-05-22T02:30:00Z", gmail_fetched=1)
    mock_s3 = MagicMock()
    with patch("services.mailback.aws.run_summary.boto3.client", return_value=mock_s3):
        ts_key = save_to_s3(summary)
    assert ts_key.endswith("delivered_reports/_runs/20250522T023000Z.json")
    assert mock_s3.put_object.call_count == 1
    body = mock_s3.put_object.call_args.kwargs["Body"].decode("utf-8")
    assert '"manifest_schema_version": 2' in body


def test_sync_runs_from_s3(bucket_env, tmp_path: Path, monkeypatch) -> None:
    runs_dir = tmp_path / "_runs"
    monkeypatch.setattr(
        "services.mailback.aws.run_summary.local_runs_dir",
        lambda: runs_dir,
    )
    mock_s3 = MagicMock()
    paginator = MagicMock()
    mock_s3.get_paginator.return_value = paginator
    paginator.paginate.return_value = [
        {
            "Contents": [
                {"Key": "delivered_reports/_runs/latest.json"},
                {"Key": "delivered_reports/_runs/20260524T054856Z.json"},
            ]
        }
    ]

    def fake_download(bucket: str, key: str, dest: str) -> None:
        Path(dest).write_text("{}", encoding="utf-8")

    mock_s3.download_file.side_effect = fake_download

    with patch("services.mailback.aws.run_summary.boto3.client", return_value=mock_s3):
        count = sync_runs_from_s3()

    assert count == 1
    assert not (runs_dir / "latest.json").is_file()
    assert (runs_dir / "20260524T054856Z.json").is_file()
    paths = list_local_runs(local_dir=runs_dir)
    assert len(paths) == 1


def test_sync_runs_from_s3_skips_existing(
    bucket_env, tmp_path: Path, monkeypatch
) -> None:
    runs_dir = tmp_path / "_runs"
    runs_dir.mkdir()
    (runs_dir / "20260524T054856Z.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(
        "services.mailback.aws.run_summary.local_runs_dir",
        lambda: runs_dir,
    )
    mock_s3 = MagicMock()
    paginator = MagicMock()
    mock_s3.get_paginator.return_value = paginator
    paginator.paginate.return_value = [
        {
            "Contents": [
                {"Key": "delivered_reports/_runs/latest.json"},
                {"Key": "delivered_reports/_runs/20260524T054856Z.json"},
            ]
        }
    ]
    with patch("services.mailback.aws.run_summary.boto3.client", return_value=mock_s3):
        count = sync_runs_from_s3()

    assert count == 0
    mock_s3.download_file.assert_not_called()
