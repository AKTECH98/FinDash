"""Project root and per-service data/schema paths."""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

_env_loaded = False


def _ensure_env_loaded() -> None:
    global _env_loaded
    if _env_loaded:
        return
    try:
        from dotenv import load_dotenv
    except ImportError:
        _env_loaded = True
        return
    env_file = PROJECT_ROOT / "config" / ".env"
    if env_file.is_file():
        load_dotenv(env_file)
    _env_loaded = True


def config_dir() -> Path:
    return PROJECT_ROOT / "config"


def databases_dir() -> Path:
    return PROJECT_ROOT / "databases"


def data_root() -> Path:
    """Runtime data root; override with FINDASH_DATA_ROOT (e.g. ../data in workspace layout)."""
    _ensure_env_loaded()
    raw = os.environ.get("FINDASH_DATA_ROOT", "").strip()
    if raw:
        p = Path(raw)
        return p if p.is_absolute() else PROJECT_ROOT / p
    return PROJECT_ROOT / "data"


def data_dir(service_name: str) -> Path:
    return data_root() / service_name


def schema_path(service_name: str) -> Path:
    return databases_dir() / service_name / "schema.sql"
