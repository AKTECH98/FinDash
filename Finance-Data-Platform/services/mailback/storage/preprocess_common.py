"""Shared preprocessing helpers for CAMS WBR reports."""

from __future__ import annotations

import re

import pandas as pd


def normalize_column_name(name: str) -> str:
    s = str(name).strip().lower()
    s = re.sub(r"[^\w]+", "_", s)
    return re.sub(r"_+", "_", s).strip("_")


def normalize_col_names(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out.columns = [normalize_column_name(c) for c in out.columns]
    return out


def convert_date_columns(df: pd.DataFrame, date_columns: tuple[str, ...]) -> pd.DataFrame:
    out = df.copy()
    for col in date_columns:
        if col not in out.columns:
            continue
        out[col] = pd.to_datetime(out[col], errors="coerce")
        if hasattr(out[col].dtype, "tz") and out[col].dt.tz is not None:
            out[col] = out[col].dt.tz_localize(None)
        out.loc[out[col].notna() & (out[col].dt.year == 1900), col] = pd.NaT
    return out


def drop_all_null_columns(df: pd.DataFrame, protected_cols: tuple[str, ...]) -> pd.DataFrame:
    drop: list[str] = []
    for col in df.columns:
        if col in protected_cols:
            continue
        series = df[col]
        if series.isna().all():
            drop.append(col)
            continue
        if series.dtype == object or str(series.dtype) == "string":
            stripped = series.astype("string").str.strip().str.lower()
            if stripped.isna().all() or (stripped.isin(("", "none", "nan")) | stripped.isna()).all():
                drop.append(col)
    if drop:
        return df.drop(columns=drop)
    return df


def date_to_iso(val: object) -> str | None:
    if val is None or val is pd.NA:
        return None
    if isinstance(val, float) and pd.isna(val):
        return None
    try:
        if pd.isna(val):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(val, pd.Timestamp):
        if pd.isna(val):
            return None
        return val.date().isoformat()
    if hasattr(val, "isoformat") and not isinstance(val, str):
        try:
            return val.date().isoformat() if hasattr(val, "date") else val.isoformat()
        except (TypeError, ValueError, AttributeError):
            pass
    s = str(val).strip()
    return s or None


def is_blank(val: object) -> bool:
    if val is None or val is pd.NA:
        return True
    if isinstance(val, float) and pd.isna(val):
        return True
    try:
        if pd.isna(val):
            return True
    except (TypeError, ValueError):
        pass
    s = str(val).strip()
    if not s:
        return True
    return s.lower() in {"#n/a", "n/a", "#na", "na", "#null!", "null", "none", "nan"}


_BROKER_ALIASES = ("broker_cod", "brokcode", "broker_code")


def ensure_broker_cod(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    if "broker_cod" in out.columns:
        return out
    for alias in _BROKER_ALIASES:
        if alias in out.columns and alias != "broker_cod":
            out = out.rename(columns={alias: "broker_cod"})
            break
    return out


def strip_string_columns(
    df: pd.DataFrame,
    *,
    exclude: tuple[str, ...] = (),
) -> pd.DataFrame:
    out = df.copy()
    for col in out.columns:
        if col in exclude:
            continue
        if out[col].dtype == object or str(out[col].dtype) == "string":
            out[col] = out[col].astype("string").str.strip()
            out.loc[out[col].eq(""), col] = pd.NA
    return out
