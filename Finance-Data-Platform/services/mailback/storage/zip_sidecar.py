"""JSON sidecar metadata stored next to each delivered ZIP."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from services.mailback.storage.delivery_paths import meta_json_rel_for_zip, s3_key_for_rel
from services.mailback.storage.metadata_normalize import normalize_metadata_for_db
from services.mailback.storage.paths import resolve_download_path

logger = logging.getLogger(__name__)

SIDECAR_VERSION = 1


def sidecar_path_for_zip(zip_path: str | Path) -> Path:
    """Absolute path to the sidecar for a local ZIP file."""
    zip_path = Path(zip_path)
    return zip_path.parent / f"{zip_path.name}.meta.json"


def sidecar_path_for_rel_zip(rel_zip: str) -> Path:
    """Absolute sidecar path from a DOWNLOAD_DIR-relative zip path."""
    return sidecar_path_for_zip(resolve_download_path(rel_zip))


def build_sidecar_payload(
    *,
    message_id: str,
    subject: str,
    mail_received_at: str,
    file_origin: str,
    zip_rel_path: str,
    file_key: str,
    source_name: str,
    kind: str,
    metadata: dict[str, str],
    download_status: str = "downloaded",
    gmail_message_id: str = "",
    gmail_thread_id: str = "",
    rfc822_message_id: str = "",
    gmail_sender: str = "",
    gmail_to: str = "",
    snippet: str = "",
) -> dict[str, Any]:
    """Build schema v1 sidecar document."""
    meta = normalize_metadata_for_db(file_origin, metadata, subject)
    payload: dict[str, Any] = {
        "version": SIDECAR_VERSION,
        "message_id": message_id,
        "subject": subject,
        "mail_received_at": mail_received_at,
        "file_origin": file_origin,
        "zip_rel_path": zip_rel_path.replace("\\", "/"),
        "s3_key": s3_key_for_rel(zip_rel_path),
        "file_key": file_key,
        "source_name": source_name,
        "kind": kind,
        "metadata": meta,
        "downloaded_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "download_status": download_status,
    }
    if gmail_message_id:
        payload["gmail_message_id"] = gmail_message_id
    if gmail_thread_id:
        payload["gmail_thread_id"] = gmail_thread_id
    if rfc822_message_id:
        payload["rfc822_message_id"] = rfc822_message_id
    if gmail_sender:
        payload["gmail_sender"] = gmail_sender
    if gmail_to:
        payload["gmail_to"] = gmail_to
    if snippet:
        payload["snippet"] = snippet
    return payload


def write_sidecar(zip_path: str | Path, payload: dict[str, Any]) -> Path:
    """Write sidecar JSON beside the ZIP file."""
    path = sidecar_path_for_zip(zip_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    logger.info("Wrote sidecar %s", path)
    return path


def read_sidecar(zip_path: str | Path) -> dict[str, Any] | None:
    """Read sidecar for a ZIP path; None if missing or invalid."""
    path = sidecar_path_for_zip(zip_path)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (json.JSONDecodeError, OSError) as exc:
        logger.warning("Could not read sidecar %s: %s", path, exc)
        return None


def read_sidecar_by_rel_zip(rel_zip: str) -> dict[str, Any] | None:
    return read_sidecar(resolve_download_path(rel_zip))


def meta_json_rel_from_zip_rel(rel_zip: str) -> str:
    return meta_json_rel_for_zip(rel_zip)
