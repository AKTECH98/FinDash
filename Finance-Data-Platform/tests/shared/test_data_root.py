"""Tests for shared path resolution."""

from __future__ import annotations

from shared.paths import PROJECT_ROOT, data_dir, data_root


def test_data_root_default_without_env(monkeypatch) -> None:
    monkeypatch.delenv("FINDASH_DATA_ROOT", raising=False)
    from shared import paths

    def _skip_dotenv() -> None:
        paths._env_loaded = True

    paths._env_loaded = False
    monkeypatch.setattr(paths, "_ensure_env_loaded", _skip_dotenv)
    assert data_root() == PROJECT_ROOT / "data"


def test_data_root_relative_env(monkeypatch) -> None:
    monkeypatch.setenv("FINDASH_DATA_ROOT", "../data")
    from shared import paths

    paths._env_loaded = False
    assert data_root() == PROJECT_ROOT / ".." / "data"


def test_data_dir_service(monkeypatch) -> None:
    monkeypatch.setenv("FINDASH_DATA_ROOT", "../data")
    from shared import paths

    paths._env_loaded = False
    assert data_dir("mailback_aws") == PROJECT_ROOT / ".." / "data" / "mailback_aws"
