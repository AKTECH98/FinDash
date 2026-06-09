"""Join slim run manifests with zip sidecar email profile fields."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from services.mailback.aws.run_summary import EmailRunRow, FileRunRow, RunSummary
from services.mailback.config import DOWNLOAD_DIR
from services.mailback.storage.zip_sidecar import read_sidecar_by_rel_zip

logger = logging.getLogger(__name__)


def _sidecar_path_from_s3_key(s3_key: str, download_dir: Path) -> Path | None:
    key = (s3_key or "").strip()
    if not key:
        return None
    marker = "delivered_reports/"
    rel = key.split(marker, 1)[-1] if marker in key else key.lstrip("/")
    if rel.lower().endswith(".zip"):
        zip_rel = rel
    elif rel.lower().endswith(".zip.meta.json"):
        zip_rel = rel[: -len(".meta.json")]
    else:
        return None
    return download_dir / f"{zip_rel}.meta.json"


def _load_sidecar_for_s3_key(
    s3_key: str,
    *,
    download_dir: Path,
    cache: dict[str, dict[str, Any]],
) -> dict[str, Any] | None:
    if s3_key in cache:
        cached = cache[s3_key]
        return cached or None
    sidecar_path = _sidecar_path_from_s3_key(s3_key, download_dir)
    data: dict[str, Any] | None = None
    if sidecar_path and sidecar_path.is_file():
        try:
            raw = json.loads(sidecar_path.read_text(encoding="utf-8"))
            data = raw if isinstance(raw, dict) else None
        except (OSError, ValueError) as exc:
            logger.debug("Could not read sidecar %s: %s", sidecar_path, exc)
    if data is None:
        rel = (s3_key or "").split("delivered_reports/", 1)[-1]
        if rel.lower().endswith(".zip"):
            data = read_sidecar_by_rel_zip(rel)
    cache[s3_key] = data or {}
    return data or None


def _apply_sidecar_to_email(email: EmailRunRow, sidecar: dict[str, Any]) -> None:
    if not sidecar:
        return
    if not email.subject:
        email.subject = str(sidecar.get("subject") or "")
    if not email.mail_received_at:
        email.mail_received_at = str(sidecar.get("mail_received_at") or "")
    if not email.gmail_message_id:
        email.gmail_message_id = str(
            sidecar.get("gmail_message_id") or sidecar.get("message_id") or ""
        )
    if not email.gmail_thread_id:
        email.gmail_thread_id = str(sidecar.get("gmail_thread_id") or "")
    if not email.rfc822_message_id:
        email.rfc822_message_id = str(sidecar.get("rfc822_message_id") or "")
    if not email.sender:
        email.sender = str(sidecar.get("gmail_sender") or sidecar.get("sender") or "")
    if not email.to_address:
        email.to_address = str(sidecar.get("gmail_to") or sidecar.get("to_address") or "")
    if not email.snippet:
        email.snippet = str(sidecar.get("snippet") or "")


def _apply_sidecar_to_file(file_row: FileRunRow, sidecar: dict[str, Any]) -> None:
    if not sidecar or file_row.subject:
        return
    file_row.subject = str(sidecar.get("subject") or "")


def enrich_run_summary(
    summary: RunSummary,
    download_dir: str | Path | None = None,
) -> RunSummary:
    """Fill missing email/file profile fields from local zip sidecars."""
    root = Path(download_dir or DOWNLOAD_DIR)
    if not root.is_dir():
        return summary

    cache: dict[str, dict[str, Any]] = {}
    files_by_message: dict[str, list[FileRunRow]] = {}
    for file_row in summary.files:
        files_by_message.setdefault(file_row.message_id, []).append(file_row)
        if file_row.s3_key:
            sidecar = _load_sidecar_for_s3_key(file_row.s3_key, download_dir=root, cache=cache)
            if sidecar:
                _apply_sidecar_to_file(file_row, sidecar)

    for email in summary.emails:
        if email.subject and email.mail_received_at:
            continue
        sidecar: dict[str, Any] | None = None
        for file_row in files_by_message.get(email.message_id, []):
            if not file_row.s3_key:
                continue
            sidecar = _load_sidecar_for_s3_key(file_row.s3_key, download_dir=root, cache=cache)
            if sidecar:
                break
        if sidecar:
            _apply_sidecar_to_email(email, sidecar)

    return summary
