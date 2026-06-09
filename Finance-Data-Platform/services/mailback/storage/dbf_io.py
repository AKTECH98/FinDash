"""Read CAMS DBF files."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pandas as pd
from dbfread import DBF


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_dbf(path: Path) -> pd.DataFrame:
    table = DBF(
        str(path),
        encoding="latin-1",
        char_decode_errors="replace",
        ignore_missing_memofile=True,
    )
    frame = pd.DataFrame(iter(table))
    if frame.empty:
        return frame
    frame.columns = [str(c) for c in frame.columns]
    return frame
