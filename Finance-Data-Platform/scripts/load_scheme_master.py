#!/usr/bin/env python3
"""Phase 1: load AMC and scheme master data into warehouse.db."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from services.ingestion.pipeline.config import OrchestratorConfig
from services.ingestion.pipeline.orchestrator import run_ingestion
from scripts._cli import add_warehouse_args


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Load AMC and scheme master (Stage 1).")
    add_warehouse_args(parser)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    config = OrchestratorConfig(
        warehouse_db=args.warehouse_db,
        reports_db=args.reports_db,
        downloads_root=args.downloads_root,
        stage=1,
    )
    summary = run_ingestion(config)
    if not summary.stage1_ran:
        print("Stage 1: skipped (sources unchanged)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
