"""Tests for S3 sync and token helpers (mocked boto3)."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest
from google.oauth2.credentials import Credentials

from services.mailback.aws import s3_sync, s3_token


@pytest.fixture
def bucket_env(monkeypatch) -> None:
    monkeypatch.setattr("services.mailback.aws.s3_sync.S3_BUCKET_NAME", "test-bucket")
    monkeypatch.setattr("services.mailback.aws.s3_token.S3_BUCKET_NAME", "test-bucket")


def test_upload_download_tree(tmp_path, bucket_env, monkeypatch) -> None:
    from services.mailback.aws.s3_catalog import S3Catalog

    download = tmp_path / "dl"
    download.mkdir()
    (download / "a.zip").write_bytes(b"z")
    (download / "a.zip.meta.json").write_bytes(b"{}")
    sub = download / "extracted"
    sub.mkdir()
    (sub / "b.dbf").write_bytes(b"d")

    mock_s3 = MagicMock()
    monkeypatch.setattr("services.mailback.aws.s3_sync.S3_REPORTS_PREFIX", "delivered_reports/")
    catalog = S3Catalog()
    with patch.object(s3_sync, "_s3_client", return_value=mock_s3):
        stats = s3_sync.upload_download_tree(str(download), catalog=catalog)
    assert stats.uploaded_total == 2
    assert stats.uploaded_zips == 1
    assert stats.uploaded_sidecars == 1
    keys = [c[0][2] for c in mock_s3.upload_file.call_args_list]
    assert "delivered_reports/a.zip" in keys
    assert "delivered_reports/a.zip.meta.json" in keys
    assert "delivered_reports/extracted/b.dbf" not in keys


def test_upload_download_tree_skips_existing_keys(tmp_path, bucket_env, monkeypatch) -> None:
    from services.mailback.aws.s3_catalog import S3Catalog

    download = tmp_path / "dl"
    download.mkdir()
    (download / "a.zip").write_bytes(b"z")

    mock_s3 = MagicMock()
    monkeypatch.setattr("services.mailback.aws.s3_sync.S3_REPORTS_PREFIX", "delivered_reports/")
    catalog = S3Catalog({"delivered_reports/a.zip"})
    with patch.object(s3_sync, "_s3_client", return_value=mock_s3):
        stats = s3_sync.upload_download_tree(str(download), catalog=catalog)
    assert stats.uploaded_total == 0
    mock_s3.upload_file.assert_not_called()


def test_sync_downloads_from_s3_skips_existing_local(tmp_path, bucket_env, monkeypatch) -> None:
    download = tmp_path / "dl"
    download.mkdir()
    existing = download / "CAMS" / "a.zip"
    existing.parent.mkdir(parents=True)
    existing.write_bytes(b"local")

    mock_s3 = MagicMock()
    mock_paginator = MagicMock()
    mock_s3.get_paginator.return_value = mock_paginator
    mock_paginator.paginate.return_value = [
        {"Contents": [{"Key": "delivered_reports/CAMS/a.zip"}]},
    ]
    monkeypatch.setattr("services.mailback.aws.s3_sync.S3_REPORTS_PREFIX", "delivered_reports/")
    with patch.object(s3_sync, "_s3_client", return_value=mock_s3):
        count = s3_sync.sync_downloads_from_s3(str(download))
    assert count == 0
    mock_s3.download_file.assert_not_called()


def test_load_credentials_from_s3_refreshes_when_expired(bucket_env) -> None:
    token = {
        "token": "t",
        "refresh_token": "r",
        "token_uri": "https://oauth2.googleapis.com/token",
        "client_id": "cid",
        "client_secret": "sec",
        "scopes": ["https://www.googleapis.com/auth/gmail.readonly"],
    }
    mock_s3 = MagicMock()
    mock_s3.get_object.return_value = {
        "Body": MagicMock(read=lambda: json.dumps(token).encode())
    }

    creds = MagicMock(spec=Credentials)
    creds.expired = True
    creds.refresh_token = "r"
    creds.valid = True

    with (
        patch.object(s3_token, "_s3_client", return_value=mock_s3),
        patch.object(s3_token, "Credentials") as mock_cred_cls,
        patch.object(s3_token, "Request"),
    ):
        mock_cred_cls.from_authorized_user_info.return_value = creds
        out = s3_token.load_credentials_from_s3()

    assert out is creds
    creds.refresh.assert_called_once()
    mock_s3.put_object.assert_called()
