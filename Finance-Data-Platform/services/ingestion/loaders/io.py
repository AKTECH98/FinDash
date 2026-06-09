"""Shared DBF and CSV read helpers."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from dbfread import DBF

from services.ingestion.utils.cleaning import convert_to_string, normalize_col_names, remove_duplicates


def read_dbf(path: Path) -> pd.DataFrame:
    df = pd.DataFrame(iter(DBF(str(path), load=True)))
    df = normalize_col_names(df)
    df = convert_to_string(df)
    return remove_duplicates(df)


def read_csv(path: Path) -> pd.DataFrame:
    if not path.is_file():
        raise FileNotFoundError(f"CSV not found: {path}")
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    df = normalize_col_names(df)
    df = convert_to_string(df)
    return remove_duplicates(df)


def read_scheme_csv(path: Path) -> pd.DataFrame:
    if not path.is_file():
        raise FileNotFoundError(f"Scheme master CSV not found: {path}")
    df = pd.read_csv(path)
    df = normalize_col_names(df)
    df = convert_to_string(df)
    return remove_duplicates(df)
