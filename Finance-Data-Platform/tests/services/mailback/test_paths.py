"""Tests for portable download path storage."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from services.mailback.config import DOWNLOAD_DIR
from services.mailback.storage import file_cleanup
from services.mailback.storage.paths import relativize_download_path, resolve_download_path


def test_relativize_under_download_dir(tmp_path, monkeypatch) -> None:
    download = tmp_path / "downloads"
    download.mkdir()
    monkeypatch.setattr(
        "services.mailback.storage.paths.DOWNLOAD_DIR",
        str(download),
    )
    file_path = download / "abc123_report.zip"
    file_path.write_bytes(b"x")
    rel = relativize_download_path(str(file_path))
    assert rel == "abc123_report.zip"
    assert resolve_download_path(rel) == str(file_path.resolve())


def test_resolve_legacy_absolute_unchanged(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(
        "services.mailback.storage.paths.DOWNLOAD_DIR",
        str(tmp_path / "downloads"),
    )
    legacy = "/tmp/downloads/old.zip"
    assert resolve_download_path(legacy) == legacy


def test_delete_report_files_resolves_relative(tmp_path, monkeypatch) -> None:
    download = tmp_path / "downloads"
    download.mkdir()
    target = download / "report.zip"
    target.write_bytes(b"zip")
    monkeypatch.setattr(
        "services.mailback.storage.paths.DOWNLOAD_DIR",
        str(download),
    )
    monkeypatch.setattr(
        "services.mailback.storage.file_cleanup.resolve_download_path",
        resolve_download_path,
    )

    deleted, errors = file_cleanup.delete_report_files(
        {"downloaded_paths": "report.zip", "zip_path": "", "extracted_path": ""}
    )
    assert deleted == [str(target.resolve())]
    assert not errors
    assert not target.exists()
