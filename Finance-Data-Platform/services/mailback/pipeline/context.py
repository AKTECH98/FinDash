"""Shared state passed between pipeline stages."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import TYPE_CHECKING

from services.mailback.pipeline.progress import PipelineProgress, ProgressCallback

if TYPE_CHECKING:
    from services.mailback.aws.run_summary import RunSummary
    from services.mailback.aws.s3_catalog import S3Catalog
    from services.mailback.storage.report_database import ReportDB


@dataclass
class PipelineContext:
    results: list[dict] = field(default_factory=list)
    extracted_map: dict[str, list[str]] = field(default_factory=dict)
    db: ReportDB | None = None
    catalog: S3Catalog | None = None
    run_summary: RunSummary | None = None
    skipped_already_processed: int = 0
    on_progress: ProgressCallback | None = None
    search_date_from: date | None = None
    search_date_to: date | None = None
    progress: PipelineProgress | None = None
    messages_to_download: list[tuple[str, dict]] = field(default_factory=list)
    filter_results: list[dict] = field(default_factory=list)

    def emit_progress(self, progress: PipelineProgress) -> None:
        if self.on_progress is not None:
            self.on_progress(progress)
