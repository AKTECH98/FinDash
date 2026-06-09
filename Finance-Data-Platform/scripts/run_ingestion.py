#!/usr/bin/env python3
"""Unified staged ingestion into warehouse.db."""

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
    parser = argparse.ArgumentParser(description="Run staged warehouse ingestion.")
    add_warehouse_args(parser)
    parser.add_argument(
        "--broker",
        action="append",
        dest="brokers",
        default=None,
        help="Limit to one or more ARN/broker codes (repeatable)",
    )
    parser.add_argument("--registrar", type=str, choices=["CAMS", "KFINTECH"], default=None)
    parser.add_argument("--stage", type=int, choices=[1, 2, 3], default=None)
    parser.add_argument(
        "--message-id",
        action="append",
        dest="message_ids",
        default=None,
        help="Ingest specific report files by message_id (repeatable)",
    )
    parser.add_argument("--strict", action="store_true", help="Fail on FK violations")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    brokers = tuple(args.brokers) if args.brokers else None
    message_ids = frozenset(args.message_ids) if args.message_ids else None
    config = OrchestratorConfig(
        warehouse_db=args.warehouse_db,
        reports_db=args.reports_db,
        downloads_root=args.downloads_root,
        brokers=brokers,
        registrar=args.registrar,
        stage=args.stage,
        message_ids=message_ids,
        strict=args.strict,
    )
    summary = run_ingestion(config)
    print(f"Run ID: {summary.run_id}")
    print(f"Stage 1 ran: {summary.stage1_ran}")
    print(f"Brokers processed: {', '.join(summary.brokers_processed) or '(none)'}")
    print(f"Conflicts logged: {summary.conflicts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
