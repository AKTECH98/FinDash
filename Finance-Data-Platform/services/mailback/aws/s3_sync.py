"""Sync mailback downloads with S3 (catalog-aware uploads)."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import boto3

from services.mailback.aws.s3_catalog import S3Catalog
from services.mailback.config import (
    DOWNLOAD_DIR,
    S3_BUCKET_NAME,
    S3_REPORTS_PREFIX,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class UploadStats:
    uploaded_total: int
    uploaded_zips: int
    uploaded_sidecars: int


def _s3_client():
    return boto3.client("s3")


def upload_download_tree(
    download_dir: str | None = None,
    *,
    prefix: str | None = None,
    catalog: S3Catalog | None = None,
) -> UploadStats:
    """
    Upload files under download_dir to S3 under delivered_reports/.

    Skips keys already present in catalog (when provided).
    Returns counts of newly uploaded files (total, zips, sidecars).
    """
    if not S3_BUCKET_NAME:
        raise RuntimeError("S3_BUCKET_NAME is not set")

    root = Path(download_dir or DOWNLOAD_DIR)
    if not root.exists():
        return UploadStats(0, 0, 0)

    s3_prefix = prefix if prefix is not None else S3_REPORTS_PREFIX
    if catalog is None:
        catalog = S3Catalog.load(prefix=s3_prefix)
    s3 = _s3_client()
    total = 0
    zips = 0
    sidecars = 0
    root_resolved = root.resolve()

    for file_path in root.rglob("*"):
        if not file_path.is_file() or file_path.name.endswith(".tmp"):
            continue
        name_lower = file_path.name.lower()
        if not (name_lower.endswith(".zip") or name_lower.endswith(".zip.meta.json")):
            logger.info("Skip upload (ZIP-only policy): %s", file_path)
            continue
        rel = file_path.resolve().relative_to(root_resolved)
        key = f"{s3_prefix}{rel.as_posix()}"
        if catalog.upload_if_absent(file_path, key, s3_client=s3):
            total += 1
            rel_posix = rel.as_posix()
            if rel_posix.endswith(".zip.meta.json"):
                sidecars += 1
            elif rel_posix.lower().endswith(".zip"):
                zips += 1

    return UploadStats(total, zips, sidecars)


def sync_downloads_from_s3(
    download_dir: str | None = None,
    *,
    prefix: str | None = None,
) -> int:
    """
    Download objects under delivered_reports/ from S3 into download_dir.

    Keys preserve relative paths under the local download root.
    Returns count of downloaded files.
    """
    if not S3_BUCKET_NAME:
        raise RuntimeError("S3_BUCKET_NAME is not set")

    root = Path(download_dir or DOWNLOAD_DIR)
    root.mkdir(parents=True, exist_ok=True)
    s3_prefix = prefix if prefix is not None else S3_REPORTS_PREFIX
    s3 = _s3_client()
    count = 0
    paginator = s3.get_paginator("list_objects_v2")

    for page in paginator.paginate(Bucket=S3_BUCKET_NAME, Prefix=s3_prefix):
        for obj in page.get("Contents") or []:
            key = obj.get("Key", "")
            if not key or key == s3_prefix or key.endswith("/"):
                continue
            rel = key[len(s3_prefix) :] if key.startswith(s3_prefix) else key
            if not rel:
                continue
            dest = root / rel
            if dest.is_file():
                logger.info("Skip download (already local): %s", dest)
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            s3.download_file(S3_BUCKET_NAME, key, str(dest))
            logger.info("Downloaded s3://%s/%s to %s", S3_BUCKET_NAME, key, dest)
            count += 1

    return count
