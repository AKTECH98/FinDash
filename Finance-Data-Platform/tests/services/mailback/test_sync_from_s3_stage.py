"""Tests for SyncFromS3Stage progress emissions."""

from __future__ import annotations

from unittest.mock import patch

from services.mailback.pipeline.context import PipelineContext
from services.mailback.pipeline.progress import LOCAL_SYNC_SUBSTEPS
from services.mailback.pipeline.stages.sync_from_s3_stage import SyncFromS3Stage


def test_sync_from_s3_emits_three_substeps() -> None:
    ctx = PipelineContext()
    emissions: list[list[str]] = []

    def on_progress(p) -> None:
        emissions.append(list(p.sync_substeps_completed))

    ctx.on_progress = on_progress

    with (
        patch(
            "services.mailback.pipeline.stages.sync_from_s3_stage.sync_downloads_from_s3",
            return_value=0,
        ),
        patch(
            "services.mailback.pipeline.stages.sync_from_s3_stage.sync_runs_from_s3",
            return_value=0,
        ),
        patch(
            "services.mailback.pipeline.stages.sync_from_s3_stage.list_local_runs",
            return_value=[],
        ),
        patch(
            "services.mailback.storage.normalized_store.sync_manifest_directory_to_db",
            return_value=0,
        ),
    ):
        SyncFromS3Stage().run(ctx)

    assert emissions[-1] == list(LOCAL_SYNC_SUBSTEPS)
    assert ctx.progress is not None
    assert ctx.progress.sync_phase == "done"
