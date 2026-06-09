"""Project root and shared workspace data paths."""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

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
    env_file = PROJECT_ROOT / ".env"
    if env_file.is_file():
        load_dotenv(env_file)
    _env_loaded = True


def data_root() -> Path:
    """Runtime data root; override with FINDASH_DATA_ROOT (e.g. ../data in workspace layout)."""
    _ensure_env_loaded()
    raw = os.environ.get("FINDASH_DATA_ROOT", "").strip()
    if raw:
        p = Path(raw)
        return p if p.is_absolute() else PROJECT_ROOT / p
    return PROJECT_ROOT / "data"
