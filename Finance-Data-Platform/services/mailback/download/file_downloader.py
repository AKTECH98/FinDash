"""Download a single file from a Gmail message; S3 catalog + sidecar mode."""

from __future__ import annotations

import base64
import logging
import os
from dataclasses import dataclass
from pathlib import Path

from services.mailback.aws.s3_catalog import S3Catalog
from services.mailback.config import FILE_ORIGIN_KFINTECH
from services.mailback.download.atomic_io import discard_temp, promote_temp, temp_path_for
from services.mailback.gmail.downloadables import DownloadableSpec
from services.mailback.gmail.gmail import GmailClient
from services.mailback.gmail.message_meta import gmail_verification_fields, message_to_addresses
from services.mailback.gmail.kfintech import (
    parse_kfintech_metadata,
    resolve_download_url,
)
from services.mailback.gmail.origin import detect_file_origin
from services.mailback.pipeline.work_items import FileWorkItem
from services.mailback.storage.delivery_paths import relative_zip_path, s3_key_for_rel
from services.mailback.storage.metadata_normalize import normalize_metadata_for_db
from services.mailback.storage.metadata_parser import parse_report_metadata
from services.mailback.storage.paths import relativize_download_path, resolve_download_path
from services.mailback.storage.zip_sidecar import build_sidecar_payload, write_sidecar

logger = logging.getLogger(__name__)

_ZIP_MAGIC = b"PK\x03\x04"


def _path_is_zip_archive(path: str) -> bool:
    try:
        with Path(path).open("rb") as f:
            return f.read(4) == _ZIP_MAGIC
    except OSError:
        return False


@dataclass
class FileDownloadResult:
    success: bool
    local_path: str | None = None
    error: str = ""
    is_zip: bool = False
    skipped_catalog: bool = False


class FileDownloadService:
    def __init__(self, gmail: GmailClient, *, catalog: S3Catalog) -> None:
        self.gmail = gmail
        self.catalog = catalog

    def parse_message_metadata(
        self,
        message_id: str,
        subject: str,
        mail_received_at: str,
        html_body: str,
        *,
        msg: dict | None = None,
    ) -> tuple[str, dict[str, str]]:
        """Parse email body metadata; return (file_origin, normalized metadata dict)."""
        origin = detect_file_origin(msg) if msg else "CAMS"
        if origin == FILE_ORIGIN_KFINTECH:
            raw = parse_kfintech_metadata(html_body) if html_body else {}
        else:
            raw = parse_report_metadata(html_body) or {}

        metadata = normalize_metadata_for_db(origin, raw, subject)
        if origin == FILE_ORIGIN_KFINTECH and not metadata.get("downloadurl"):
            url = resolve_download_url(html_body or "", raw) or ""
            if url:
                metadata["downloadurl"] = url
        return origin, metadata

    def _download_dir_for_origin(self, origin: str) -> str:
        path = Path(self.gmail.download_dir) / origin
        path.mkdir(parents=True, exist_ok=True)
        return str(path)

    def _spec_from_item(self, item: FileWorkItem) -> DownloadableSpec:
        return DownloadableSpec(
            file_key=item.file_key,
            source_name=item.source_name,
            kind=item.kind,
            attachment_id=item.attachment_id,
            link_url=item.link_url,
        )

    def download_file(
        self,
        item: FileWorkItem,
        msg: dict,
        *,
        mail_received_at: str,
    ) -> FileDownloadResult:
        html_body, _ = GmailClient.get_body(msg["payload"])
        origin, metadata = self.parse_message_metadata(
            item.message_id, item.subject, mail_received_at, html_body, msg=msg
        )

        spec = self._spec_from_item(item)
        rel_zip = relative_zip_path(origin, item.message_id, spec)
        s3_key = s3_key_for_rel(rel_zip)

        if self.catalog.exists(s3_key):
            logger.info("Skip download (already in S3): %s", s3_key)
            return FileDownloadResult(
                success=True,
                is_zip=rel_zip.lower().endswith(".zip"),
                skipped_catalog=True,
            )

        dest_dir = self._download_dir_for_origin(origin)
        prefix = item.message_id[:8]
        planned_name = Path(rel_zip).name

        try:
            if item.kind == "attachment":
                path = self._download_attachment(
                    msg, spec, prefix, dest_dir=dest_dir, planned_name=planned_name
                )
            else:
                path = self._download_link(
                    msg,
                    spec,
                    dest_dir=dest_dir,
                    target_filename=planned_name,
                )
        except Exception as exc:
            logger.exception(
                "Download error message_id=%s file=%s",
                item.message_id,
                item.file_key,
            )
            return FileDownloadResult(success=False, error=str(exc))

        if not path:
            return FileDownloadResult(success=False, error="download failed")

        is_zip = path.lower().endswith(".zip") or _path_is_zip_archive(path)
        if not is_zip:
            error = "Download did not return a ZIP archive (HTML/PDF/other response)"
            logger.warning(
                "Non-ZIP response message_id=%s path=%s origin=%s",
                item.message_id,
                path,
                origin,
            )
            try:
                Path(path).unlink(missing_ok=True)
            except OSError:
                pass
            return FileDownloadResult(success=False, error=error)

        stored = relativize_download_path(path)
        verification = gmail_verification_fields(msg)
        payload = build_sidecar_payload(
            message_id=item.message_id,
            subject=item.subject,
            mail_received_at=mail_received_at,
            file_origin=origin,
            zip_rel_path=stored,
            file_key=item.file_key,
            source_name=item.source_name,
            kind=item.kind,
            metadata=metadata,
            gmail_message_id=verification.get("gmail_message_id") or item.message_id,
            gmail_thread_id=verification.get("gmail_thread_id") or "",
            rfc822_message_id=verification.get("rfc822_message_id") or "",
            gmail_sender=verification.get("sender") or "",
            gmail_to=message_to_addresses(msg),
            snippet=verification.get("snippet") or "",
        )
        write_sidecar(path, payload)

        return FileDownloadResult(
            success=True,
            local_path=resolve_download_path(stored),
            is_zip=is_zip,
        )

    def _finalize_path(self, final_path: str | Path) -> str | None:
        final = Path(final_path)
        tmp = temp_path_for(final)
        if tmp.exists():
            promote_temp(tmp, final)
            return str(final.resolve())
        if final.exists():
            return str(final.resolve())
        return None

    def _download_attachment(
        self,
        msg: dict,
        spec: DownloadableSpec,
        prefix: str,
        *,
        dest_dir: str,
        planned_name: str | None = None,
    ) -> str | None:
        att = (
            self.gmail.service.users()
            .messages()
            .attachments()
            .get(
                userId="me",
                messageId=msg["id"],
                id=spec.attachment_id,
            )
            .execute()
        )
        data = base64.urlsafe_b64decode(att["data"])
        name = planned_name or f"{prefix}_{spec.source_name}"
        filepath = os.path.join(dest_dir, name)
        final = Path(filepath)
        if final.exists():
            return self._finalize_path(final)

        tmp = temp_path_for(final)
        try:
            with tmp.open("wb") as f:
                f.write(data)
            return self._finalize_path(final)
        except OSError:
            discard_temp(tmp)
            return None

    def _download_link(
        self,
        msg: dict,
        spec: DownloadableSpec,
        *,
        dest_dir: str,
        target_filename: str,
    ) -> str | None:
        return self.gmail.downloader.download(
            spec.link_url or "",
            prefix="",
            finalize=self._finalize_path,
            dest_dir=dest_dir,
            target_filename=target_filename,
        )
