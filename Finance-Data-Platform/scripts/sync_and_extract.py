#!/usr/bin/env python3
"""Extract ZIPs only (sync is handled by run_mailback / sync_downloads.sh)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.mailback.pipeline.context import PipelineContext
from services.mailback.pipeline.stages.extract_stage import ExtractStage


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="List ZIP paths under the download tree without extracting",
    )
    args = parser.parse_args()
    if args.dry_run:
        from services.mailback.config import DOWNLOAD_DIR
        from services.mailback.pipeline.stages.extract_stage import _iter_zip_files

        root = Path(DOWNLOAD_DIR).resolve()
        for z in _iter_zip_files(root):
            print(z)
        return 0

    ctx = PipelineContext()
    ExtractStage().run(ctx)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
