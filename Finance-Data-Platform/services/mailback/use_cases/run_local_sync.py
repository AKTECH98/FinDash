"""Run the local mailback pipeline (S3 sync + extract) and build a post-run summary."""

from __future__ import annotations

import contextlib
import io
import logging
import os
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from services.mailback.aws.run_summary import utc_now_iso
from services.mailback.models.run_manifest import (
    build_failed_manifest,
    generate_run_id,
    persist_failed_local_manifest,
)
from services.mailback.models.stage_result import StageResult, metrics_from_progress
from services.mailback.pipeline.context import PipelineContext
from services.mailback.pipeline.stages import STAGE_LABELS, default_stages

if TYPE_CHECKING:
    from services.mailback.pipeline.progress import PipelineProgress

logger = logging.getLogger(__name__)


def _build_post_sync_summary(
    ctx: PipelineContext,
    *,
    progress: PipelineProgress | None = None,
) -> dict[str, Any]:
    """Summarize file-level metrics and per-email rows from a completed run."""
    from services.mailback.config import DB_PATH
    from services.mailback.storage.report_database import ReportDB

    run_rows: list[dict[str, Any]] = []
    message_ids = {r.get("message_id") for r in ctx.results if r.get("message_id")}

    with ReportDB(DB_PATH) as db:
        for message_id in sorted(message_ids):
            row = db.get_message_download_state(message_id)
            if not row:
                continue
            subject = (row.get("subject") or "")[:80]
            paths = (row.get("downloaded_paths") or "").strip()
            local_paths = [p.strip() for p in paths.split(",") if p.strip()]
            zip_path = row.get("zip_path") or ""
            if zip_path and zip_path not in local_paths:
                local_paths = [zip_path] + local_paths

            extracted_parts: list[str] = []
            if row.get("extracted_path"):
                for part in row["extracted_path"].split(","):
                    p = part.strip()
                    if p:
                        extracted_parts.append(os.path.basename(p))

            status = row.get("download_status", "—")
            run_rows.append({
                "subject": subject,
                "report_no": row.get("report_no") or "—",
                "report_request_no": row.get("report_request_no") or "—",
                "zip_file": os.path.basename(zip_path) if zip_path else "—",
                "extracted": ", ".join(extracted_parts) if extracted_parts else "—",
                "status": status,
            })

    p = progress
    return {
        "files_matched": p.files_matched if p else 0,
        "emails_with_downloadables": p.emails_with_downloadables if p else 0,
        "files_downloaded": p.files_downloaded if p else 0,
        "files_extracted": p.files_extracted if p else 0,
        "files_failed": p.files_failed if p else 0,
        "run_rows": run_rows,
    }


def run_local_mailback_sync(
    *,
    on_progress: Callable[[PipelineProgress], None] | None = None,
    run_stage: Callable[[int, str, Callable[[], None]], None] | None = None,
    capture_stdout: bool = True,
) -> dict[str, Any]:
    """Execute local sync + extract stages; return dashboard summary metrics.

    The returned dict includes an additive ``stage_results`` list (serialized
    :class:`~services.mailback.models.stage_result.StageResult`) for each stage.
    """
    run_id = generate_run_id()
    started_at = utc_now_iso()
    ctx = PipelineContext()
    if on_progress is not None:
        ctx.on_progress = on_progress

    stages = list(zip(STAGE_LABELS, default_stages(), strict=True))
    stage_results: list[StageResult] = []
    stdout_cm = contextlib.redirect_stdout(io.StringIO()) if capture_stdout else contextlib.nullcontext()

    with stdout_cm:
        for i, (label, stage) in enumerate(stages):
            def _run() -> None:
                stage.run(ctx)

            try:
                if run_stage is not None:
                    run_stage(i, label, _run)
                else:
                    _run()
                stage_results.append(
                    StageResult(
                        stage_name=label,
                        status="success",
                        metrics=metrics_from_progress(ctx.progress),
                    )
                )
            except Exception as exc:
                stage_results.append(
                    StageResult(
                        stage_name=label,
                        status="failed",
                        metrics=metrics_from_progress(ctx.progress),
                        errors=[str(exc)],
                    )
                )
                failed_manifest = build_failed_manifest(
                    run_id=run_id,
                    source="local",
                    started_at=started_at,
                    failed_at=utc_now_iso(),
                    error=exc,
                    stage=label,
                    partial_summary=ctx.run_summary,
                )
                try:
                    persist_failed_local_manifest(failed_manifest)
                except Exception:
                    logger.exception(
                        "Failed to persist local failed manifest for run_id=%s",
                        run_id,
                    )
                raise

        if ctx.db is not None:
            ctx.db.close()
            ctx.db = None

    summary = _build_post_sync_summary(ctx, progress=ctx.progress)
    summary["stage_results"] = [result.to_dict() for result in stage_results]

    try:
        from services.mailback.storage.normalized_store import record_local_pipeline_run_to_db

        progress = ctx.progress
        record_local_pipeline_run_to_db(
            run_id=run_id,
            started_at=started_at,
            finished_at=utc_now_iso(),
            total_scanned=progress.files_matched if progress else 0,
            total_downloaded=progress.files_extracted if progress else 0,
            total_skipped=0,
            total_failed=progress.files_failed if progress else 0,
        )
    except Exception:
        logger.warning(
            "Failed to record local pipeline run in reports.db",
            exc_info=True,
        )

    return summary
