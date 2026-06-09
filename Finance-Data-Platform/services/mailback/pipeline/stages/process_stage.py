"""Search, filter, and sequential download pipeline stage (Gmail; S3 catalog mode)."""

from __future__ import annotations

import json
import logging
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from services.mailback.aws.run_summary import (
    EmailRunRow,
    FileRunRow,
    RunSummary,
    utc_now_iso,
)
from services.mailback.aws.s3_catalog import S3Catalog
from services.mailback.config import DOWNLOAD_DIR
from services.mailback.download.atomic_io import cleanup_stale_temps
from services.mailback.download.file_downloader import FileDownloadService
from services.mailback.gmail import GmailClient, authenticate
from services.mailback.gmail.date_range import search_date_range_label
from services.mailback.gmail.downloadables import DownloadableSpec, collect_download_specs
from services.mailback.gmail.message_meta import (
    gmail_verification_fields,
    message_received_at,
    message_to_addresses,
)
from services.mailback.pipeline.context import PipelineContext
from services.mailback.pipeline.eligibility import classify_message, message_subject
from services.mailback.pipeline.progress import PipelineProgress
from services.mailback.pipeline.work_items import FileWorkItem
from services.mailback.storage.delivery_paths import relative_zip_path, s3_key_for_rel

logger = logging.getLogger(__name__)


@dataclass
class _CatalogRunTracker:
    started_at: str
    search_window: str
    file_rows: list[FileRunRow] = field(default_factory=list)
    email_index: dict[str, EmailRunRow] = field(default_factory=dict)
    downloaded_new: int = 0
    skipped_s3: int = 0
    failed: int = 0

    def ensure_email(
        self,
        message_id: str,
        subject: str,
        mail_received_at: str,
        *,
        eligible: bool,
        reason: str,
        gmail_message_id: str = "",
        gmail_thread_id: str = "",
        rfc822_message_id: str = "",
        sender: str = "",
        to_address: str = "",
        snippet: str = "",
    ) -> EmailRunRow:
        if message_id not in self.email_index:
            self.email_index[message_id] = EmailRunRow(
                message_id=message_id,
                subject=subject,
                mail_received_at=mail_received_at,
                eligible=eligible,
                reason=reason,
                gmail_message_id=gmail_message_id or message_id,
                gmail_thread_id=gmail_thread_id,
                rfc822_message_id=rfc822_message_id,
                sender=sender,
                to_address=to_address,
                snippet=snippet,
            )
        else:
            row = self.email_index[message_id]
            if gmail_message_id and not row.gmail_message_id:
                row.gmail_message_id = gmail_message_id
            if gmail_thread_id and not row.gmail_thread_id:
                row.gmail_thread_id = gmail_thread_id
            if rfc822_message_id and not row.rfc822_message_id:
                row.rfc822_message_id = rfc822_message_id
            if sender and not row.sender:
                row.sender = sender
            if to_address and not row.to_address:
                row.to_address = to_address
            if snippet and not row.snippet:
                row.snippet = snippet
        return self.email_index[message_id]

    def record_file(
        self,
        message_id: str,
        subject: str,
        source_name: str,
        s3_key: str,
        outcome: str,
    ) -> None:
        self.file_rows.append(
            FileRunRow(
                message_id=message_id,
                subject=subject,
                source_name=source_name,
                s3_key=s3_key,
                outcome=outcome,  # type: ignore[arg-type]
            )
        )
        row = self.email_index.get(message_id)
        if row is None:
            return
        if outcome == "downloaded":
            row.downloaded_new += 1
            self.downloaded_new += 1
        elif outcome == "skipped_s3":
            row.skipped_s3 += 1
            self.skipped_s3 += 1
        elif outcome == "failed":
            row.failed += 1
            self.failed += 1

    def build_summary(
        self,
        *,
        gmail_fetched: int,
        emails_with_files: int,
        files_matched: int,
    ) -> RunSummary:
        return RunSummary(
            emails=list(self.email_index.values()),
            gmail_fetched=gmail_fetched,
            emails_with_files=emails_with_files,
            files_matched=files_matched,
            downloaded_new=self.downloaded_new,
            skipped_s3=self.skipped_s3,
            failed=self.failed,
            started_at=self.started_at,
            finished_at=utc_now_iso(),
            search_window=self.search_window,
            files=self.file_rows,
        )


class ProcessStage:
    """Gmail search and download using S3 catalog skip + zip sidecars (Lambda)."""

    def run(self, ctx: PipelineContext) -> None:
        logger.info("STEP · Process (S3 catalog mode)")
        removed = cleanup_stale_temps(DOWNLOAD_DIR)
        if removed:
            logger.info("Cleaned %s stale temp file(s)", removed)

        catalog = ctx.catalog if ctx.catalog is not None else S3Catalog.load()
        search_window = search_date_range_label(
            ctx.search_date_from, ctx.search_date_to
        )
        tracker = _CatalogRunTracker(
            started_at=utc_now_iso(),
            search_window=search_window,
        )
        progress = PipelineProgress(stage="search")
        ctx.progress = progress
        msg_cache: dict[str, dict] = {}

        def emit() -> None:
            ctx.emit_progress(progress)

        def push_detail(line: str) -> None:
            progress.push_current_detail(line)
            emit()

        creds = authenticate()
        client = GmailClient(
            creds,
            download_dir=DOWNLOAD_DIR,
            on_download_activity=push_detail,
        )
        downloader = FileDownloadService(client, catalog=catalog)

        self._run_pipeline_body(
            ctx,
            progress,
            msg_cache,
            downloader,
            catalog=catalog,
            catalog_tracker=tracker,
            emit=emit,
        )

    def _run_pipeline_body(
        self,
        ctx: PipelineContext,
        progress: PipelineProgress,
        msg_cache: dict[str, dict],
        downloader: FileDownloadService,
        *,
        catalog: S3Catalog,
        catalog_tracker: _CatalogRunTracker,
        emit,
    ) -> None:
        logger.info(
            "Gmail search window: %s",
            search_date_range_label(ctx.search_date_from, ctx.search_date_to),
        )
        creds_client = downloader.gmail
        stubs = creds_client.search_messages(
            date_from=ctx.search_date_from,
            date_to=ctx.search_date_to,
        )
        progress.stage = "search"
        emit()

        progress.stage = "filter"
        progress.filter_total = len(stubs)
        progress.filter_done = 0
        emit()

        work_items: list[FileWorkItem] = []
        emails_with_files: set[str] = set()
        emails_with_specs: set[str] = set()
        filter_results: list[dict[str, Any]] = []
        files_per_message: dict[str, int] = defaultdict(int)

        for stub in stubs:
            message_id = stub["id"]
            msg = creds_client.fetch_message(message_id)
            msg_cache[message_id] = msg
            subject = message_subject(msg)
            received = message_received_at(msg)
            verification = gmail_verification_fields(msg)

            progress.current_subject = subject
            progress.filter_done += 1
            emit()

            eligibility = classify_message(msg, gmail=creds_client)
            filter_results.append({
                "message_id": message_id,
                "subject": subject,
                "mail_received_at": received,
                "eligible": eligibility.eligible,
                "reason": eligibility.reason,
            })
            catalog_tracker.ensure_email(
                message_id,
                subject,
                received,
                eligible=eligibility.eligible,
                reason=eligibility.reason,
                gmail_message_id=verification["gmail_message_id"],
                gmail_thread_id=verification["gmail_thread_id"],
                rfc822_message_id=verification["rfc822_message_id"],
                sender=verification["sender"],
                to_address=message_to_addresses(msg),
                snippet=verification["snippet"],
            )

            if not eligibility.eligible:
                continue

            html_body, _ = GmailClient.get_body(msg["payload"])
            origin, _ = downloader.parse_message_metadata(
                message_id, subject, received, html_body, msg=msg
            )

            specs = collect_download_specs(msg)
            if specs:
                emails_with_specs.add(message_id)
            if not specs:
                continue

            queued_for_message = 0
            for spec in specs:
                dl_spec = DownloadableSpec(
                    file_key=spec.file_key,
                    source_name=spec.source_name,
                    kind=spec.kind,
                    attachment_id=spec.attachment_id,
                    link_url=spec.link_url,
                )
                rel = relative_zip_path(origin, message_id, dl_spec)
                s3_key = s3_key_for_rel(rel)
                if catalog.exists(s3_key):
                    catalog_tracker.record_file(
                        message_id,
                        subject,
                        spec.source_name,
                        s3_key,
                        "skipped_s3",
                    )
                    continue
                work_items.append(
                    FileWorkItem.from_spec(message_id, subject, spec)
                )
                emails_with_files.add(message_id)
                files_per_message[message_id] += 1
                queued_for_message += 1

            if queued_for_message:
                row = catalog_tracker.email_index.get(message_id)
                if row:
                    row.files_queued = queued_for_message

        progress.files_matched = len(work_items)
        progress.emails_with_downloadables = len(emails_with_files)
        progress.current_subject = ""
        progress.current_file = ""
        ctx.filter_results = filter_results
        ctx.messages_to_download = [
            (item.message_id, msg_cache[item.message_id]) for item in work_items
        ]
        emit()

        if not work_items and not emails_with_files:
            logger.info("No files to download this run")
            progress.stage = "done"
            emit()
            ctx.results = []
            ctx.run_summary = catalog_tracker.build_summary(
                gmail_fetched=progress.filter_total,
                emails_with_files=len(emails_with_specs),
                files_matched=0,
            )
            logger.info(
                "run_summary %s",
                json.dumps(ctx.run_summary.to_dict(), default=str),
            )
            return

        progress.stage = "process"
        emit()

        for item in work_items:
            msg = msg_cache[item.message_id]
            received = message_received_at(msg)
            mid = item.message_id
            fname = item.source_name
            progress.current_subject = item.subject
            progress.current_file = fname
            progress.begin_current_file(fname)
            if item.kind == "attachment":
                progress.push_current_detail("Downloading via Gmail API")
            emit()

            dl_spec = DownloadableSpec(
                file_key=item.file_key,
                source_name=item.source_name,
                kind=item.kind,
                attachment_id=item.attachment_id,
                link_url=item.link_url,
            )
            html_body, _ = GmailClient.get_body(msg["payload"])
            origin, _ = downloader.parse_message_metadata(
                item.message_id,
                item.subject,
                received,
                html_body,
                msg=msg,
            )

            result = downloader.download_file(
                item, msg, mail_received_at=received or ""
            )

            rel = relative_zip_path(
                origin,
                item.message_id,
                dl_spec,
            )
            s3_key = s3_key_for_rel(rel)

            if result.skipped_catalog:
                file_outcome = "skipped (S3)"
                catalog_tracker.record_file(
                    mid, item.subject, fname, s3_key, "skipped_s3"
                )
            elif result.success:
                catalog_tracker.record_file(
                    mid, item.subject, fname, s3_key, "downloaded"
                )
                progress.files_downloaded += 1
                if result.is_zip:
                    progress.zips_queued += 1
                file_outcome = "success"
            else:
                catalog_tracker.record_file(
                    mid, item.subject, fname, s3_key, "failed"
                )
                progress.files_failed += 1
                file_outcome = "failed download"

            progress.finish_current_file(fname, file_outcome)
            progress.current_file = ""
            emit()

        ctx.results = _build_results_catalog(emails_with_files, msg_cache)

        progress.stage = "done"
        progress.current_subject = ""
        progress.current_file = ""
        emit()

        ctx.run_summary = catalog_tracker.build_summary(
            gmail_fetched=progress.filter_total,
            emails_with_files=len(emails_with_specs),
            files_matched=progress.files_matched,
        )
        logger.info(
            "run_summary %s",
            json.dumps(ctx.run_summary.to_dict(), default=str),
        )
        logger.info("run_summary %s", ctx.run_summary.to_log_line())

        logger.info(
            "Process complete: %s downloaded, %s failed",
            progress.files_downloaded,
            progress.files_failed,
        )


def _build_results_catalog(
    message_ids: set[str],
    msg_cache: dict[str, dict],
) -> list[dict]:
    results: list[dict] = []
    for message_id in message_ids:
        msg = msg_cache.get(message_id, {})
        subject = message_subject(msg) if msg else ""
        html_body, _ = GmailClient.get_body(msg["payload"]) if msg else ("", "")
        results.append({
            "message_id": message_id,
            "subject": subject,
            "html_body": html_body,
            "files": [],
            "skipped": False,
            "download_failed": False,
        })
    return results
