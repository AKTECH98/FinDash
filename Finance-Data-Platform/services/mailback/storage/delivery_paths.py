"""Deterministic S3/local paths for delivered report ZIPs and sidecars."""

from __future__ import annotations

from services.mailback.config import S3_REPORTS_PREFIX
from services.mailback.gmail.downloadables import DownloadableSpec
from services.mailback.gmail.utils import safe_filename


def relative_zip_path(origin: str, message_id: str, spec: DownloadableSpec) -> str:
    """Relative path under DOWNLOAD_DIR: {origin}/{message_id[:8]}_{source_name}."""
    prefix = (message_id or "")[:8]
    name = safe_filename(spec.source_name)
    # KFintech/CAMS link downloads are password-protected ZIPs; KFintech responses
    # often omit .zip in the URL/filename.
    if spec.kind == "link" and not name.lower().endswith(".zip"):
        name = f"{name}.zip"
    return f"{origin}/{prefix}_{name}".replace("\\", "/")


def meta_json_rel_for_zip(rel_zip: str) -> str:
    """Sidecar path: same as zip with .meta.json suffix."""
    rel = rel_zip.replace("\\", "/")
    return f"{rel}.meta.json"


def s3_key_for_rel(rel: str) -> str:
    """Full S3 object key under the reports prefix."""
    rel = rel.replace("\\", "/").lstrip("/")
    prefix = S3_REPORTS_PREFIX
    if prefix and not prefix.endswith("/"):
        prefix += "/"
    return f"{prefix}{rel}"
