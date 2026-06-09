"""Tests for atomic temp file I/O."""

from __future__ import annotations

from pathlib import Path

from services.mailback.download.atomic_io import (
    discard_temp,
    promote_temp,
    save_bytes_atomic,
    temp_path_for,
)


def test_promote_temp_creates_final_file(tmp_path: Path) -> None:
    final = tmp_path / "report.zip"
    tmp = temp_path_for(final)
    tmp.write_bytes(b"pk-content")
    promote_temp(tmp, final)
    assert final.is_file()
    assert not tmp.exists()


def test_discard_temp_removes_file(tmp_path: Path) -> None:
    final = tmp_path / "report.zip"
    tmp = temp_path_for(final)
    tmp.write_bytes(b"x")
    discard_temp(tmp)
    assert not tmp.exists()
    assert not final.exists()


def test_save_bytes_atomic(tmp_path: Path) -> None:
    final = tmp_path / "out.bin"
    save_bytes_atomic(final, b"hello")
    assert final.read_bytes() == b"hello"
