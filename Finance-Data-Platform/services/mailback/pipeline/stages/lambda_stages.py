"""AWS Lambda pipeline: Gmail search and download only (no ZIP extract, no reports.db)."""

from __future__ import annotations

from services.mailback.pipeline.stages.process_stage import ProcessStage

LAMBDA_STAGE_LABELS = ("Process",)


def default_lambda_stages() -> list[ProcessStage]:
    return [ProcessStage()]
