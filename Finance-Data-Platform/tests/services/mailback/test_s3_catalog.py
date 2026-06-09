"""Tests for S3 catalog skip-if-present uploads."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from services.mailback.aws.s3_catalog import S3Catalog


@pytest.fixture
def bucket_env(monkeypatch) -> None:
    monkeypatch.setattr("services.mailback.aws.s3_catalog.S3_BUCKET_NAME", "test-bucket")


def test_upload_if_absent_skips_existing_key(tmp_path, bucket_env) -> None:
    local = tmp_path / "a.zip"
    local.write_bytes(b"z")
    catalog = S3Catalog({"delivered_reports/a.zip"})
    mock_s3 = MagicMock()
    uploaded = catalog.upload_if_absent(local, "delivered_reports/a.zip", s3_client=mock_s3)
    assert uploaded is False
    mock_s3.upload_file.assert_not_called()


def test_upload_if_absent_uploads_new_key(tmp_path, bucket_env) -> None:
    local = tmp_path / "b.zip"
    local.write_bytes(b"z")
    catalog = S3Catalog()
    mock_s3 = MagicMock()
    uploaded = catalog.upload_if_absent(local, "delivered_reports/b.zip", s3_client=mock_s3)
    assert uploaded is True
    mock_s3.upload_file.assert_called_once_with(
        str(local), "test-bucket", "delivered_reports/b.zip"
    )
    assert catalog.exists("delivered_reports/b.zip")


def test_catalog_load(monkeypatch, bucket_env) -> None:
    mock_s3 = MagicMock()
    mock_paginator = MagicMock()
    mock_s3.get_paginator.return_value = mock_paginator
    mock_paginator.paginate.return_value = [
        {"Contents": [{"Key": "delivered_reports/a.zip"}]},
    ]
    monkeypatch.setattr(
        "services.mailback.aws.s3_catalog.S3_REPORTS_PREFIX",
        "delivered_reports/",
    )
    with patch("services.mailback.aws.s3_catalog.boto3.client", return_value=mock_s3):
        catalog = S3Catalog.load()
    assert catalog.exists("delivered_reports/a.zip")
