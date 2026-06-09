"""Lambda run summary: counters, S3 manifest, local cache for dashboard."""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

import boto3

from services.mailback.config import (
    DB_PATH,
    S3_BUCKET_NAME,
    S3_REPORTS_PREFIX,
    S3_RUNS_PREFIX,
)

logger = logging.getLogger(__name__)

FileOutcome = Literal["downloaded", "skipped_s3", "failed"]
MANIFEST_SCHEMA_VERSION = 2


@dataclass
class FileRunRow:
    message_id: str
    source_name: str
    s3_key: str
    outcome: FileOutcome
    subject: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_manifest_dict(self, *, slim: bool = True) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "message_id": self.message_id,
            "source_name": self.source_name,
            "s3_key": self.s3_key,
            "outcome": self.outcome,
        }
        if not slim and self.subject:
            payload["subject"] = self.subject
        return payload


@dataclass
class EmailRunRow:
    message_id: str
    subject: str
    mail_received_at: str
    eligible: bool
    reason: str
    gmail_message_id: str = ""
    gmail_thread_id: str = ""
    rfc822_message_id: str = ""
    sender: str = ""
    to_address: str = ""
    snippet: str = ""
    files_queued: int = 0
    downloaded_new: int = 0
    skipped_s3: int = 0
    failed: int = 0

    def has_file_outcome(self) -> bool:
        return (
            self.files_queued > 0
            or self.downloaded_new > 0
            or self.skipped_s3 > 0
            or self.failed > 0
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_manifest_dict(self, *, slim: bool = True) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "message_id": self.message_id,
            "eligible": self.eligible,
            "reason": self.reason,
            "files_queued": self.files_queued,
            "downloaded_new": self.downloaded_new,
            "skipped_s3": self.skipped_s3,
            "failed": self.failed,
        }
        include_profile = not slim or not self.has_file_outcome()
        if include_profile:
            if self.subject:
                payload["subject"] = self.subject
            if self.mail_received_at:
                payload["mail_received_at"] = self.mail_received_at
            if self.gmail_message_id:
                payload["gmail_message_id"] = self.gmail_message_id
            if self.gmail_thread_id:
                payload["gmail_thread_id"] = self.gmail_thread_id
            if self.rfc822_message_id:
                payload["rfc822_message_id"] = self.rfc822_message_id
            if self.sender:
                payload["sender"] = self.sender
            if self.to_address:
                payload["to_address"] = self.to_address
            if self.snippet:
                payload["snippet"] = self.snippet
        return payload


@dataclass
class RunSummary:
    gmail_fetched: int = 0
    emails_with_files: int = 0
    files_matched: int = 0
    downloaded_new: int = 0
    skipped_s3: int = 0
    failed: int = 0
    uploaded_total: int = 0
    uploaded_zips: int = 0
    uploaded_sidecars: int = 0
    started_at: str = ""
    finished_at: str = ""
    search_window: str = ""
    emails: list[EmailRunRow] = field(default_factory=list)
    files: list[FileRunRow] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "gmail_fetched": self.gmail_fetched,
            "emails_with_files": self.emails_with_files,
            "files_matched": self.files_matched,
            "downloaded_new": self.downloaded_new,
            "skipped_s3": self.skipped_s3,
            "failed": self.failed,
            "uploaded_total": self.uploaded_total,
            "uploaded_zips": self.uploaded_zips,
            "uploaded_sidecars": self.uploaded_sidecars,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "search_window": self.search_window,
            "emails": [e.to_dict() for e in self.emails],
            "files": [f.to_dict() for f in self.files],
        }

    def to_manifest_dict(self, *, slim: bool = True) -> dict[str, Any]:
        payload = self.to_dict()
        payload["emails"] = [e.to_manifest_dict(slim=slim) for e in self.emails]
        payload["files"] = [f.to_manifest_dict(slim=slim) for f in self.files]
        if slim:
            payload["manifest_schema_version"] = MANIFEST_SCHEMA_VERSION
        return payload

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RunSummary:
        emails = [_email_row_from_dict(row) for row in data.get("emails") or []]
        files = [_file_row_from_dict(row) for row in data.get("files") or []]
        return cls(
            gmail_fetched=int(data.get("gmail_fetched") or 0),
            emails_with_files=int(data.get("emails_with_files") or 0),
            files_matched=int(data.get("files_matched") or 0),
            downloaded_new=int(data.get("downloaded_new") or 0),
            skipped_s3=int(data.get("skipped_s3") or 0),
            failed=int(data.get("failed") or 0),
            uploaded_total=int(data.get("uploaded_total") or 0),
            uploaded_zips=int(data.get("uploaded_zips") or 0),
            uploaded_sidecars=int(data.get("uploaded_sidecars") or 0),
            started_at=str(data.get("started_at") or ""),
            finished_at=str(data.get("finished_at") or ""),
            search_window=str(data.get("search_window") or ""),
            emails=emails,
            files=files,
        )

    def to_log_line(self) -> str:
        return (
            f"gmail_fetched={self.gmail_fetched} "
            f"emails_with_files={self.emails_with_files} "
            f"files_matched={self.files_matched} "
            f"downloaded_new={self.downloaded_new} "
            f"skipped_s3={self.skipped_s3} "
            f"failed={self.failed} "
            f"uploaded_zips={self.uploaded_zips} "
            f"uploaded_sidecars={self.uploaded_sidecars}"
        )

    def merge_upload_stats(
        self,
        *,
        uploaded_total: int,
        uploaded_zips: int,
        uploaded_sidecars: int,
    ) -> None:
        self.uploaded_total = uploaded_total
        self.uploaded_zips = uploaded_zips
        self.uploaded_sidecars = uploaded_sidecars
        if not self.finished_at:
            self.finished_at = _utc_now_iso()


def _email_row_from_dict(row: dict[str, Any]) -> EmailRunRow:
    return EmailRunRow(
        message_id=str(row.get("message_id") or ""),
        subject=str(row.get("subject") or ""),
        mail_received_at=str(row.get("mail_received_at") or ""),
        eligible=bool(row.get("eligible")),
        reason=str(row.get("reason") or ""),
        gmail_message_id=str(row.get("gmail_message_id") or ""),
        gmail_thread_id=str(row.get("gmail_thread_id") or ""),
        rfc822_message_id=str(row.get("rfc822_message_id") or ""),
        sender=str(row.get("sender") or ""),
        to_address=str(row.get("to_address") or ""),
        snippet=str(row.get("snippet") or ""),
        files_queued=int(row.get("files_queued") or 0),
        downloaded_new=int(row.get("downloaded_new") or 0),
        skipped_s3=int(row.get("skipped_s3") or 0),
        failed=int(row.get("failed") or 0),
    )


def _file_row_from_dict(row: dict[str, Any]) -> FileRunRow:
    return FileRunRow(
        message_id=str(row.get("message_id") or ""),
        source_name=str(row.get("source_name") or ""),
        s3_key=str(row.get("s3_key") or ""),
        outcome=row.get("outcome") or "failed",  # type: ignore[arg-type]
        subject=str(row.get("subject") or ""),
    )


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


_utc_now_iso = utc_now_iso  # module-internal alias


def _runs_prefix() -> str:
    base = S3_REPORTS_PREFIX
    runs = S3_RUNS_PREFIX.strip("/")
    if not runs:
        runs = "_runs"
    return f"{base}{runs}/"


def local_runs_dir() -> Path:
    return Path(DB_PATH).parent / "_runs"


LATEST_MANIFEST_NAME = "latest.json"


def list_local_runs(*, local_dir: Path | None = None) -> list[Path]:
    """Timestamped run manifest JSON files, newest filename first (excludes latest.json)."""
    root = local_dir or local_runs_dir()
    if not root.is_dir():
        return []
    paths = [p for p in root.glob("*.json") if p.name != LATEST_MANIFEST_NAME]
    return sorted(paths, key=lambda p: p.name, reverse=True)


def sync_runs_from_s3(*, local_dir: Path | None = None) -> int:
    """
    Download timestamped run manifests under delivered_reports/_runs/ from S3.

    Skips latest.json (legacy) and keys that already exist locally.
    Returns count of files downloaded this call.
    """
    if not S3_BUCKET_NAME:
        raise RuntimeError("S3_BUCKET_NAME is not set")

    root = local_dir or local_runs_dir()
    root.mkdir(parents=True, exist_ok=True)
    prefix = _runs_prefix()
    s3 = boto3.client("s3")
    count = 0
    paginator = s3.get_paginator("list_objects_v2")

    for page in paginator.paginate(Bucket=S3_BUCKET_NAME, Prefix=prefix):
        for obj in page.get("Contents") or []:
            key = obj.get("Key", "")
            if not key or key == prefix or not key.endswith(".json"):
                continue
            rel = key[len(prefix) :] if key.startswith(prefix) else key
            if not rel or "/" in rel or rel == LATEST_MANIFEST_NAME:
                continue
            dest = root / rel
            if dest.is_file():
                logger.info("Skip run manifest (already local): %s", dest)
                continue
            s3.download_file(S3_BUCKET_NAME, key, str(dest))
            logger.info("Downloaded run manifest s3://%s/%s to %s", S3_BUCKET_NAME, key, dest)
            count += 1

    return count


def _manifest_s3_key(run_id: str) -> str:
    return f"{_runs_prefix()}{run_id}.json"


def save_to_s3(
    summary: RunSummary,
    *,
    run_id: str | None = None,
    started_at: str | None = None,
) -> str:
    """Write run manifest to S3. Returns the S3 object key."""
    if not S3_BUCKET_NAME:
        raise RuntimeError("S3_BUCKET_NAME is not set")

    if run_id is None:
        ts = summary.finished_at or _utc_now_iso()
        run_id = ts.replace(":", "").replace("-", "")

    timestamp_key = _manifest_s3_key(run_id)
    payload = summary.to_manifest_dict(slim=True)
    payload["run_id"] = run_id
    if started_at:
        payload["started_at"] = started_at
    payload["status"] = "success"
    body = json.dumps(payload, indent=2)

    s3 = boto3.client("s3")
    s3.put_object(
        Bucket=S3_BUCKET_NAME,
        Key=timestamp_key,
        Body=body.encode("utf-8"),
        ContentType="application/json",
    )
    logger.info("Saved run summary to s3://%s/%s", S3_BUCKET_NAME, timestamp_key)
    return timestamp_key


def save_failed_manifest_to_s3(manifest: Any) -> str | None:
    """Persist a failed run manifest to S3. Returns the S3 key or None if skipped."""
    from services.mailback.models.run_manifest import (
        RunManifest,
        manifest_write_payload,
    )

    if not S3_BUCKET_NAME:
        logger.warning("S3_BUCKET_NAME not set; skipping failed run manifest upload")
        return None

    if not isinstance(manifest, RunManifest):
        raise TypeError("manifest must be a RunManifest")

    timestamp_key = _manifest_s3_key(manifest.run_id)
    body = json.dumps(manifest_write_payload(manifest), indent=2)

    s3 = boto3.client("s3")
    s3.put_object(
        Bucket=S3_BUCKET_NAME,
        Key=timestamp_key,
        Body=body.encode("utf-8"),
        ContentType="application/json",
    )
    logger.info("Saved failed run manifest to s3://%s/%s", S3_BUCKET_NAME, timestamp_key)
    return timestamp_key
