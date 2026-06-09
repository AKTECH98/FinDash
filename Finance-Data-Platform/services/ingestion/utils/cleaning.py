"""Shared dataframe cleaning helpers (from exploration notebooks)."""

from __future__ import annotations

import pandas as pd


def normalize_col_names(df_data: pd.DataFrame) -> pd.DataFrame:
    df_data = df_data.copy()
    df_data.columns = df_data.columns.str.lower()
    df_data.columns = df_data.columns.str.replace(" ", "_")
    df_data.columns = df_data.columns.str.replace("-", "_")
    df_data.columns = df_data.columns.str.replace("(", "")
    df_data.columns = df_data.columns.str.replace(")", "")
    return df_data


def remove_duplicates(df_data: pd.DataFrame, exclude_cols: list[str] | None = None) -> pd.DataFrame:
    exclude_cols = exclude_cols or []
    df_data = df_data.drop_duplicates()
    keep_condition = df_data.notna().any() | df_data.columns.isin(exclude_cols)
    return df_data.loc[:, keep_condition]


def convert_to_date(df_data: pd.DataFrame) -> pd.DataFrame:
    df_data = df_data.copy()
    date_cols = [col for col in df_data.columns if "date" in col]
    for col in date_cols:
        df_data[col] = pd.to_datetime(df_data[col], errors="coerce", dayfirst=True)
    return df_data


def convert_to_string(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    obj_cols = df.columns[df.dtypes == "object"]
    for col in obj_cols:
        df[col] = df[col].astype("string").str.strip()
    return df
