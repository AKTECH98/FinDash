#!/usr/bin/env python3
"""List Gmail messages that pass the same filters as the mailback pipeline.

Uses GMAIL_QUERY, date window, excluded subjects, and classify_message eligibility.
Prints only sender and To addresses for eligible messages.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import sys
from datetime import date, datetime
from io import StringIO
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from services.mailback.config import DOWNLOAD_DIR
from services.mailback.gmail import GmailClient
from services.mailback.gmail.auth import authenticate_local
from services.mailback.gmail.date_range import search_date_range_label
from services.mailback.gmail.message_meta import message_from_address, message_to_addresses
from services.mailback.pipeline.eligibility import classify_message

logger = logging.getLogger(__name__)


def _parse_date(value: str) -> date:
    return datetime.strptime(value, "%Y-%m-%d").date()


def fetch_eligible_addresses(
    client: GmailClient,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
) -> list[dict[str, str]]:
    """Return sender/to pairs for messages that pass mailback eligibility."""
    stubs = client.search_messages(date_from=date_from, date_to=date_to)
    rows: list[dict[str, str]] = []

    for stub in stubs:
        msg = client.fetch_message(stub["id"])
        eligibility = classify_message(msg, gmail=client)
        if not eligibility.eligible:
            continue

        sender = message_from_address(msg)
        to_addr = message_to_addresses(msg)
        rows.append({"from": sender, "to": to_addr})

    return rows


def _print_tsv(rows: list[dict[str, str]]) -> None:
    for row in rows:
        print(f"{row['from']}\t{row['to']}")


def _print_json(rows: list[dict[str, str]]) -> None:
    print(json.dumps(rows, indent=2))


def _print_csv(rows: list[dict[str, str]]) -> None:
    buffer = StringIO()
    writer = csv.DictWriter(buffer, fieldnames=["from", "to"])
    writer.writeheader()
    writer.writerows(rows)
    print(buffer.getvalue(), end="")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "List sender and To addresses for Gmail messages that pass "
            "the same search and eligibility filters as mailback."
        ),
    )
    parser.add_argument(
        "--date-from",
        type=_parse_date,
        metavar="YYYY-MM-DD",
        help="Inclusive search start (default: GMAIL_DATE_FROM or yesterday)",
    )
    parser.add_argument(
        "--date-to",
        type=_parse_date,
        metavar="YYYY-MM-DD",
        help="Inclusive search end (default: GMAIL_DATE_TO or today)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print JSON instead of tab-separated from/to lines",
    )
    parser.add_argument(
        "--csv",
        action="store_true",
        help="Print CSV with from,to headers",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    window = search_date_range_label(args.date_from, args.date_to)
    logger.info("Gmail search window: %s", window)

    try:
        client = GmailClient(authenticate_local(), DOWNLOAD_DIR)
        rows = fetch_eligible_addresses(
            client,
            date_from=args.date_from,
            date_to=args.date_to,
        )
    except Exception:
        logger.exception("Failed to list mailback-eligible Gmail messages")
        return 1

    logger.info("Eligible messages: %s", len(rows))

    if args.json:
        _print_json(rows)
    elif args.csv:
        _print_csv(rows)
    else:
        _print_tsv(rows)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
