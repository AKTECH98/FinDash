"""CAMS + KFintech mailback: Lambda Gmail download to S3; local sync + ZIP extract."""

from services.mailback.pipeline.context import PipelineContext
from services.mailback.pipeline.runner import MailbackPipeline
from services.mailback.pipeline.stages.lambda_stages import (
    LAMBDA_STAGE_LABELS,
    default_lambda_stages,
)


def build_lambda_pipeline() -> MailbackPipeline:
    """Gmail download to S3; catalog skip; run summary manifest."""
    return MailbackPipeline(default_lambda_stages())


def build_local_pipeline() -> MailbackPipeline:
    from services.mailback.pipeline.stages.local_stages import default_local_stages

    return MailbackPipeline(default_local_stages())


def build_pipeline() -> MailbackPipeline:
    """Local sync + extract (alias for build_local_pipeline)."""
    return build_local_pipeline()


def __getattr__(name: str):
    if name in ("LOCAL_STAGE_LABELS", "STAGE_LABELS", "default_stages", "default_local_stages"):
        from services.mailback.pipeline.stages import local_stages

        return getattr(local_stages, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "MailbackPipeline",
    "PipelineContext",
    "build_lambda_pipeline",
    "build_local_pipeline",
    "build_pipeline",
    "default_lambda_stages",
    "LAMBDA_STAGE_LABELS",
]
