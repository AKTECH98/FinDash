#!/usr/bin/env python3
"""Fetch Gmail messages matching a pipeline message_id.

Uses config/tokens/gmail.json directly (ignores S3_BUCKET_NAME).
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from dataclasses import asdict
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from services.mailback.config import DOWNLOAD_DIR, GMAIL_ACCOUNT_INDEX
from services.mailback.gmail import GmailClient
from services.mailback.gmail.auth import authenticate_local
from services.mailback.gmail_links import build_gmail_thread_url
from services.mailback.use_cases.get_gmail_message_inspector import (
    GmailMessageSummary,
    fetch_matching_gmail_messages,
)

logger = logging.getLogger(__name__)


def _print_summary(rows: list[GmailMessageSummary], *, message_id: str) -> None:
    print(f"Found {len(rows)} matching message(s) for message_id={message_id}")
    thread_id = rows[0].gmail_thread_id if rows else ""
    if thread_id:
        thread_url = build_gmail_thread_url(thread_id, account_index=GMAIL_ACCOUNT_INDEX)
        if thread_url:
            print(f"Thread URL: {thread_url}")
    print()

    for index, row in enumerate(rows, start=1):
        print(f"[{index}] gmail_message_id={row.gmail_message_id}")
        print(f"    match_source: {row.match_source}")
        print(f"    subject: {row.subject}")
        print(f"    from: {row.sender or '—'}")
        print(f"    received: {row.received_at or '—'}")
        print(f"    thread_id: {row.gmail_thread_id or '—'}")
        print(f"    rfc822_message_id: {row.rfc822_message_id or '—'}")
        print(f"    labels: {', '.join(row.labels) if row.labels else '—'}")
        print(f"    snippet: {row.snippet or '—'}")
        print(f"    gmail_url: {row.gmail_url or '—'}")
        print()


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Fetch Gmail messages for a pipeline message_id. "
            "Looks up the seed message, RFC822 Message-ID matches, "
            "and optionally all messages in the same thread."
        ),
    )
    parser.add_argument(
        "message_id",
        help="Gmail API message id stored in reports.db (messages.message_id)",
    )
    parser.add_argument(
        "--no-thread",
        action="store_true",
        help="Skip fetching other messages in the same Gmail thread",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print machine-readable JSON instead of a text summary",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    try:
        client = GmailClient(authenticate_local(), DOWNLOAD_DIR)
        rows = fetch_matching_gmail_messages(
            client,
            args.message_id,
            include_thread=not args.no_thread,
        )
    except Exception:
        logger.exception("Failed to fetch Gmail messages for message_id=%s", args.message_id)
        return 1

    if not rows:
        logger.error("No messages found for message_id=%s", args.message_id)
        return 1

    if args.json:
        payload = [asdict(row) for row in rows]
        print(json.dumps(payload, indent=2))
    else:
        _print_summary(rows, message_id=args.message_id)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
