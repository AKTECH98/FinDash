"""Pipeline stage registry (Lambda vs local split keeps the deploy zip small)."""

from __future__ import annotations

from services.mailback.pipeline.stages.lambda_stages import (
    LAMBDA_STAGE_LABELS,
    ProcessStage,
    default_lambda_stages,
)


def default_local_stages():
    from services.mailback.pipeline.stages.local_stages import default_local_stages as _fn

    return _fn()


def default_stages():
    return default_local_stages()


def __getattr__(name: str):
    if name in ("LOCAL_STAGE_LABELS", "STAGE_LABELS"):
        from services.mailback.pipeline.stages import local_stages

        return getattr(local_stages, name)
    if name == "ExtractStage":
        from services.mailback.pipeline.stages.extract_stage import ExtractStage

        return ExtractStage
    if name == "SyncFromS3Stage":
        from services.mailback.pipeline.stages.sync_from_s3_stage import SyncFromS3Stage

        return SyncFromS3Stage
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "ExtractStage",
    "ProcessStage",
    "SyncFromS3Stage",
    "LAMBDA_STAGE_LABELS",
    "LOCAL_STAGE_LABELS",
    "STAGE_LABELS",
    "default_lambda_stages",
    "default_local_stages",
    "default_stages",
]
