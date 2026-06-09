"""Structured result for a single mailback pipeline stage."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, TYPE_CHECKING

if TYPE_CHECKING:
    from services.mailback.pipeline.progress import PipelineProgress


@dataclass
class StageResult:
    stage_name: str
    status: str
    metrics: dict[str, int] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "stage_name": self.stage_name,
            "status": self.status,
            "metrics": dict(self.metrics),
            "errors": list(self.errors),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StageResult:
        metrics_raw = data.get("metrics") or {}
        metrics = {str(k): int(v) for k, v in metrics_raw.items()}
        errors_raw = data.get("errors") or []
        errors = [str(e) for e in errors_raw]
        return cls(
            stage_name=str(data.get("stage_name") or ""),
            status=str(data.get("status") or ""),
            metrics=metrics,
            errors=errors,
        )


def metrics_from_progress(progress: PipelineProgress | None) -> dict[str, int]:
    """Snapshot pipeline counters for stage result metrics."""
    if progress is None:
        return {}
    return {
        "files_matched": int(progress.files_matched),
        "emails_with_downloadables": int(progress.emails_with_downloadables),
        "files_downloaded": int(progress.files_downloaded),
        "files_extracted": int(progress.files_extracted),
        "files_failed": int(progress.files_failed),
    }
