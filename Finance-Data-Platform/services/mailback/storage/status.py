"""Download lifecycle status constants for reports."""

from __future__ import annotations

PENDING = "pending"
DOWNLOADING = "downloading"
DOWNLOADED = "downloaded"
FAILED = "failed"
NO_CONTENT = "no_content"
SKIPPED = "skipped"
EXTRACTED = "extracted"

ALL_STATUSES = frozenset({
    PENDING,
    DOWNLOADING,
    DOWNLOADED,
    EXTRACTED,
    FAILED,
    NO_CONTENT,
    SKIPPED,
})
