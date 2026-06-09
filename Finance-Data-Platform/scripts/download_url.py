#!/usr/bin/env python3
"""Download a single mailback/KFintech/CAMS report URL."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from services.mailback.config import DOWNLOAD_DIR  # noqa: E402
from services.mailback.gmail.downloader import FileDownloader  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Download a report from a KFintech/CAMS email link."
    )
    parser.add_argument("url", help="Full https://scdelivery.kfintech.com/... or similar URL")
    parser.add_argument(
        "--prefix",
        default="manual",
        help="Filename prefix (default: manual)",
    )
    args = parser.parse_args()

    downloader = FileDownloader(str(DOWNLOAD_DIR))
    path = downloader.download(args.url, prefix=args.prefix)
    if path:
        print(f"\nSaved to: {path}")
        return 0

    print(
        "\nDownload failed. KFintech may block non-Indian IPs after redirect.\n"
        "  Connect an Indian VPN and re-run this script.",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
