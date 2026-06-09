"""Pipeline orchestrator."""

import logging
from typing import Protocol

from services.mailback.pipeline.context import PipelineContext

logger = logging.getLogger(__name__)


class PipelineStage(Protocol):
    def run(self, ctx: PipelineContext) -> None: ...


class MailbackPipeline:
    """Runs a sequence of pipeline stages against shared context."""

    def __init__(self, stages: list[PipelineStage]):
        self.stages = stages

    def run(self, *, catalog=None) -> PipelineContext:
        logger.info("Mailback pipeline: %s stage(s)", len(self.stages))

        ctx = PipelineContext(catalog=catalog)
        for stage in self.stages:
            stage.run(ctx)
        return ctx
