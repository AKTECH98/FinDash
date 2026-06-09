"""Ingest ZIP sidecar metadata into local reports.db."""

from __future__ import annotations

import logging
from typing import Any

from services.mailback.storage import status as dl_status
from services.mailback.storage.report_database import ReportDB

logger = logging.getLogger(__name__)


def ingest_sidecar_to_db(db: ReportDB, sidecar: dict[str, Any]) -> str | None:
    """
    Upsert reports row from a sidecar document.

    Returns message_id if ingested, None if sidecar lacks message_id.
    """
    message_id = (sidecar.get("message_id") or "").strip()
    if not message_id:
        return None

    subject = sidecar.get("subject") or ""
    mail_received_at = sidecar.get("mail_received_at") or None
    file_origin = sidecar.get("file_origin")
    zip_rel = (sidecar.get("zip_rel_path") or "").strip()
    metadata = sidecar.get("metadata") or {}

    db.ensure_message(
        message_id,
        subject,
        mail_received_at=mail_received_at,
        file_origin=file_origin,
        gmail_message_id=(sidecar.get("gmail_message_id") or message_id) or None,
        gmail_thread_id=sidecar.get("gmail_thread_id") or None,
        rfc822_message_id=sidecar.get("rfc822_message_id") or None,
        gmail_sender=sidecar.get("gmail_sender") or None,
        gmail_to=sidecar.get("gmail_to") or None,
        snippet=sidecar.get("snippet") or None,
    )
    db.upsert_message_metadata(
        message_id,
        subject=subject,
        mail_received_at=mail_received_at,
        metadata=metadata if isinstance(metadata, dict) else {},
        zip_path=zip_rel or None,
        file_origin=file_origin,
    )
    status = sidecar.get("download_status") or dl_status.DOWNLOADED
    db.set_download_status(
        message_id,
        status,
        subject=subject,
        clear_error=True,
    )
    if zip_rel:
        db.append_downloaded_path(message_id, zip_rel)
    logger.info("Ingested sidecar for message_id=%s zip=%s", message_id, zip_rel)
    return message_id


def record_extract_failure(
    db: ReportDB,
    sidecar: dict[str, Any],
    *,
    file_rel: str,
    error: str,
    error_code: str,
) -> str | None:
    """
    Upsert a message row when local extract fails.

    Returns message_id if recorded, None if sidecar lacks message_id.
    """
    message_id = (sidecar.get("message_id") or "").strip()
    if not message_id:
        return None

    subject = sidecar.get("subject") or ""
    mail_received_at = sidecar.get("mail_received_at") or None
    file_origin = sidecar.get("file_origin")
    file_rel = (file_rel or sidecar.get("zip_rel_path") or "").strip()
    metadata = sidecar.get("metadata") or {}
    error_text = f"{error_code}: {error}".strip(": ")

    db.ensure_message(
        message_id,
        subject,
        mail_received_at=mail_received_at,
        file_origin=file_origin,
        gmail_message_id=(sidecar.get("gmail_message_id") or message_id) or None,
        gmail_thread_id=sidecar.get("gmail_thread_id") or None,
        rfc822_message_id=sidecar.get("rfc822_message_id") or None,
        gmail_sender=sidecar.get("gmail_sender") or None,
        gmail_to=sidecar.get("gmail_to") or None,
        snippet=sidecar.get("snippet") or None,
    )
    db.upsert_message_metadata(
        message_id,
        subject=subject,
        mail_received_at=mail_received_at,
        metadata=metadata if isinstance(metadata, dict) else {},
        zip_path=file_rel or None,
        file_origin=file_origin,
    )
    db.set_download_status(
        message_id,
        dl_status.FAILED,
        subject=subject,
        zip_path=file_rel or None,
        error=error_text,
        increment_attempts=True,
    )
    if file_rel:
        db.append_downloaded_path(message_id, file_rel)
    logger.info(
        "Recorded extract failure for message_id=%s file=%s error=%s",
        message_id,
        file_rel,
        error_text,
    )
    return message_id
