"""Tests for sync_downloads_from_s3."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import services.mailback.aws.s3_sync as s3_sync


def test_sync_downloads_from_s3_downloads_files(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(s3_sync, "S3_BUCKET_NAME", "test-bucket")
    monkeypatch.setattr(s3_sync, "S3_REPORTS_PREFIX", "delivered_reports/")
    download_dir = tmp_path / "downloads"
    download_dir.mkdir()

    mock_s3 = MagicMock()
    mock_paginator = MagicMock()
    mock_s3.get_paginator.return_value = mock_paginator
    mock_paginator.paginate.return_value = [
        {
            "Contents": [
                {"Key": "delivered_reports/CAMS/foo.zip"},
                {"Key": "delivered_reports/"},
            ]
        }
    ]

    def fake_download(bucket, key, dest):
        Path(dest).write_bytes(b"zip-bytes")

    mock_s3.download_file.side_effect = fake_download

    with patch.object(s3_sync, "_s3_client", return_value=mock_s3):
        count = s3_sync.sync_downloads_from_s3(str(download_dir))

    assert count == 1
    assert (download_dir / "CAMS" / "foo.zip").read_bytes() == b"zip-bytes"
