"""Local pipeline: S3 sync and password-protected ZIP extract."""

from __future__ import annotations

from services.mailback.pipeline.stages.extract_stage import ExtractStage
from services.mailback.pipeline.stages.sync_from_s3_stage import SyncFromS3Stage

LOCAL_STAGE_LABELS = ("Sync from S3", "Extract ZIPs")
STAGE_LABELS = LOCAL_STAGE_LABELS


def default_local_stages() -> list[SyncFromS3Stage | ExtractStage]:
    return [SyncFromS3Stage(), ExtractStage()]


def default_stages() -> list[SyncFromS3Stage | ExtractStage]:
    return default_local_stages()
