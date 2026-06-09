"""Atomic file writes via temporary paths."""

from __future__ import annotations

import logging
import os
import time
from pathlib import Path

logger = logging.getLogger(__name__)

TEMP_SUFFIX = ".tmp"


def temp_path_for(final_path: str | Path) -> Path:
    """Return the temporary path used before atomic promotion."""
    final = Path(final_path)
    return final.with_suffix(final.suffix + TEMP_SUFFIX)


def promote_temp(tmp_path: str | Path, final_path: str | Path) -> Path:
    """Atomically move tmp to final path (same filesystem)."""
    tmp = Path(tmp_path)
    final = Path(final_path)
    final.parent.mkdir(parents=True, exist_ok=True)
    os.replace(tmp, final)
    logger.debug("Promoted %s -> %s", tmp, final)
    return final


def save_bytes_atomic(final_path: str | Path, data: bytes) -> Path:
    """Write bytes to a temp file and atomically promote to final_path."""
    final = Path(final_path)
    final.parent.mkdir(parents=True, exist_ok=True)
    tmp = temp_path_for(final)
    with tmp.open("wb") as f:
        f.write(data)
    return promote_temp(tmp, final)


def discard_temp(tmp_path: str | Path) -> None:
    """Remove a temporary file if it exists."""
    path = Path(tmp_path)
    if path.exists():
        path.unlink()
        logger.debug("Discarded temp %s", path)


def cleanup_stale_temps(download_dir: str | Path, max_age_hours: float = 24) -> int:
    """Delete *.tmp files older than max_age_hours under download_dir."""
    root = Path(download_dir)
    if not root.is_dir():
        return 0
    cutoff = time.time() - max_age_hours * 3600
    removed = 0
    for tmp in root.rglob(f"*{TEMP_SUFFIX}"):
        try:
            if tmp.is_file() and tmp.stat().st_mtime < cutoff:
                tmp.unlink()
                removed += 1
        except OSError as exc:
            logger.warning("Could not remove stale temp %s: %s", tmp, exc)
    if removed:
        logger.info("Removed %s stale .tmp file(s) from %s", removed, root)
    return removed
