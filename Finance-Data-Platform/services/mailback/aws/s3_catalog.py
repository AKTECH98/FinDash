"""S3 key catalog for skip-if-present upload and download logic."""

from __future__ import annotations

import logging
from pathlib import Path

import boto3

from services.mailback.config import S3_BUCKET_NAME, S3_REPORTS_PREFIX

logger = logging.getLogger(__name__)


class S3Catalog:
    """In-memory set of S3 object keys under the reports prefix."""

    def __init__(self, keys: set[str] | None = None) -> None:
        self._keys: set[str] = keys if keys is not None else set()

    @classmethod
    def load(cls, *, prefix: str | None = None) -> S3Catalog:
        if not S3_BUCKET_NAME:
            raise RuntimeError("S3_BUCKET_NAME is not set")
        s3_prefix = prefix if prefix is not None else S3_REPORTS_PREFIX
        s3 = boto3.client("s3")
        keys: set[str] = set()
        paginator = s3.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=S3_BUCKET_NAME, Prefix=s3_prefix):
            for obj in page.get("Contents") or []:
                key = obj.get("Key", "")
                if key and not key.endswith("/"):
                    keys.add(key)
        logger.info(
            "Loaded %s S3 key(s) from s3://%s/%s",
            len(keys),
            S3_BUCKET_NAME,
            s3_prefix,
        )
        return cls(keys)

    def exists(self, key: str) -> bool:
        return key in self._keys

    def add(self, key: str) -> None:
        self._keys.add(key)

    def upload_if_absent(
        self,
        local_path: str | Path,
        key: str,
        *,
        s3_client=None,
    ) -> bool:
        """
        Upload local file if key is not in the catalog.

        Returns True if uploaded, False if skipped (already in catalog).
        """
        if self.exists(key):
            logger.info("Skip upload (already in S3): s3://%s/%s", S3_BUCKET_NAME, key)
            return False
        if not S3_BUCKET_NAME:
            raise RuntimeError("S3_BUCKET_NAME is not set")
        client = s3_client or boto3.client("s3")
        client.upload_file(str(local_path), S3_BUCKET_NAME, key)
        self.add(key)
        logger.info("Uploaded s3://%s/%s", S3_BUCKET_NAME, key)
        return True
