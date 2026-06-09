"""Shared value coercion for loader DataFrames."""

from __future__ import annotations

import pandas as pd


def as_text(value: object, *, required: bool = False, field_name: str = "") -> str | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        text = ""
    elif pd.isna(value):
        text = ""
    else:
        text = str(value).strip()

    if required and not text:
        raise ValueError(f"Empty required field: {field_name}")
    return text or None


def as_text_required(value: object, field_name: str) -> str:
    result = as_text(value, required=True, field_name=field_name)
    assert result is not None
    return result


def round_float(value: object, *, places: int = 4) -> float | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if pd.isna(value):
        return None
    try:
        return round(float(value), places)
    except (TypeError, ValueError):
        return None


def as_float(value: object, *, places: int | None = 4) -> float | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if pd.isna(value):
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    if places is None:
        return parsed
    return round(parsed, places)


def as_percentage(value: object, *, places: int = 2) -> float | None:
    return as_float(value, places=places)


def pick_col(row_dict: dict, *names: str) -> str | None:
    for name in names:
        if name in row_dict:
            val = as_text(row_dict[name])
            if val is not None:
                return val
    return None
