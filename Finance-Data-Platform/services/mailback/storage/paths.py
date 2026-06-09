"""Resolve stored download paths for local disk and Lambda."""

from __future__ import annotations

import os
from pathlib import Path

from services.mailback.config import DOWNLOAD_DIR


def relativize_download_path(absolute_path: str) -> str:
    """Store paths relative to DOWNLOAD_DIR when possible."""
    path = Path(absolute_path)
    if not path.is_absolute():
        return str(path).replace("\\", "/")
    try:
        rel = path.resolve().relative_to(Path(DOWNLOAD_DIR).resolve())
        return str(rel).replace("\\", "/")
    except ValueError:
        return str(path.resolve())


def resolve_download_path(stored: str) -> str:
    """Turn a DB-stored path into an absolute filesystem path."""
    stored = (stored or "").strip()
    if not stored:
        return stored
    if os.path.isabs(stored):
        return stored
    return str((Path(DOWNLOAD_DIR) / stored).resolve())
