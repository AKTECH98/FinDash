#!/usr/bin/env python3
"""Shared CLI arguments for warehouse ingestion scripts."""

from __future__ import annotations

import argparse
from pathlib import Path

from services.ingestion.config import DEFAULT_DOWNLOADS_ROOT, DEFAULT_REPORTS_DB, DEFAULT_WAREHOUSE_DB


def add_warehouse_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--warehouse-db",
        type=Path,
        default=DEFAULT_WAREHOUSE_DB,
        help="Target SQLite database (default: data/ingestion/warehouse.db)",
    )
    parser.add_argument(
        "--reports-db",
        type=Path,
        default=DEFAULT_REPORTS_DB,
        help="CAMS reports.db for mailback metadata",
    )
    parser.add_argument(
        "--downloads-root",
        type=Path,
        default=DEFAULT_DOWNLOADS_ROOT,
        help="Root directory for downloaded report files",
    )
