"""Pull delivered_reports from S3 (local pipeline; reports.db is local-only)."""

from __future__ import annotations

import logging

from services.mailback.aws.run_summary import list_local_runs, sync_runs_from_s3
from services.mailback.aws.s3_sync import sync_downloads_from_s3
from services.mailback.pipeline.context import PipelineContext
from services.mailback.pipeline.progress import PipelineProgress

logger = logging.getLogger(__name__)


class SyncFromS3Stage:
    def run(self, ctx: PipelineContext) -> None:
        logger.info("STEP · Sync from S3 (delivered_reports only)")
        progress = PipelineProgress(stage="search", sync_phase="downloads")
        ctx.progress = progress
        ctx.emit_progress(progress)

        count = sync_downloads_from_s3()
        logger.info("Downloaded %s file(s) from S3", count)
        progress.complete_sync_substep("downloads")
        progress.sync_phase = "run_manifests"
        ctx.emit_progress(progress)

        try:
            runs_count = sync_runs_from_s3()
            logger.info("Downloaded %s run manifest(s) from S3", runs_count)
        except RuntimeError:
            logger.info("S3_BUCKET_NAME not set; skipping run manifest sync")
            runs_count = 0
        progress.complete_sync_substep("run_manifests")
        progress.sync_phase = "db_sync"
        ctx.emit_progress(progress)

        cached = list_local_runs()
        if cached:
            logger.info("Lambda run manifest(s) available locally (%s file(s))", len(cached))
        elif runs_count == 0:
            logger.info("No Lambda run summary on S3 to cache")

        try:
            from services.mailback.storage.normalized_store import sync_manifest_directory_to_db

            synced = sync_manifest_directory_to_db()
            if synced:
                logger.info("Synced %s run manifest(s) into normalized tables", synced)
        except Exception:
            logger.warning(
                "Failed to sync run manifests into normalized tables",
                exc_info=True,
            )

        progress.complete_sync_substep("db_sync")
        progress.sync_phase = "done"
        progress.stage = "done"
        ctx.emit_progress(progress)
