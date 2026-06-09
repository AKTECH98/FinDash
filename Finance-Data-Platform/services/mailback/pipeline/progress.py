"""Progress snapshots for pipeline UI callbacks."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Callable, Literal

StageName = Literal["search", "filter", "process", "done"]
SyncPhase = Literal["", "downloads", "run_manifests", "db_sync", "extract", "done"]

WEIGHT_FILTER = 0.05
WEIGHT_PROCESS = 0.95

LOCAL_WEIGHT_STAGE1 = 0.40
LOCAL_WEIGHT_STAGE2 = 0.60
LOCAL_SYNC_SUBSTEPS = ("downloads", "run_manifests", "db_sync")

_SYNC_PHASE_LABELS: dict[str, str] = {
    "downloads": "Downloading files from S3",
    "run_manifests": "Downloading run manifests",
    "db_sync": "Syncing manifests to database",
    "extract": "Extracting ZIPs",
    "done": "Complete",
}

ProgressCallback = Callable[["PipelineProgress"], None]


def _detail_deque() -> deque[str]:
    return deque(maxlen=20)


@dataclass
class PipelineProgress:
    stage: StageName = "search"
    files_matched: int = 0
    emails_with_downloadables: int = 0
    files_downloaded: int = 0
    files_extracted: int = 0
    files_failed: int = 0
    zips_queued: int = 0
    filter_done: int = 0
    filter_total: int = 0
    current_subject: str = ""
    current_file: str = ""
    # UI download activity: compact history + verbose lines for the active file only
    file_history: list[tuple[str, str]] = field(default_factory=list)
    current_file_name: str = ""
    current_file_details: deque[str] = field(default_factory=_detail_deque)
    # Local Refresh/Sync pipeline (Stage 1 sub-steps + Stage 2 extract)
    sync_phase: SyncPhase = ""
    sync_substeps_completed: list[str] = field(default_factory=list)

    @property
    def _filter_fraction(self) -> float:
        if self.filter_total <= 0:
            return 1.0 if self.stage in ("process", "done") else 0.0
        return min(1.0, self.filter_done / self.filter_total)

    @property
    def _process_fraction(self) -> float:
        if self.files_matched <= 0:
            return 1.0 if self.stage == "done" else 0.0
        return min(
            1.0,
            self.files_downloaded / self.files_matched if self.files_matched else 1.0,
        )

    @property
    def overall_fraction(self) -> float:
        if self.stage == "search":
            return 0.0
        if self.stage == "done":
            return 1.0
        if self.stage == "filter":
            return min(1.0, WEIGHT_FILTER * self._filter_fraction)
        return min(1.0, WEIGHT_FILTER + WEIGHT_PROCESS * self._process_fraction)

    @property
    def overall_percent(self) -> int:
        return int(round(min(1.0, max(0.0, self.overall_fraction)) * 100))

    @property
    def _local_stage1_fraction(self) -> float:
        completed = len(self.sync_substeps_completed)
        if self.sync_phase == "done":
            return 1.0
        if self.sync_phase in LOCAL_SYNC_SUBSTEPS and self.sync_phase not in self.sync_substeps_completed:
            return min(1.0, (completed + 0.5) / len(LOCAL_SYNC_SUBSTEPS))
        return min(1.0, completed / len(LOCAL_SYNC_SUBSTEPS))

    @property
    def _local_stage2_fraction(self) -> float:
        if self.sync_phase == "done":
            return 1.0
        if self.files_matched <= 0:
            return 0.0
        done = self.files_extracted + self.files_failed
        return min(1.0, done / self.files_matched)

    @property
    def local_overall_fraction(self) -> float:
        if not self.sync_phase:
            return self.overall_fraction
        if self.sync_phase == "done":
            return 1.0
        if self.sync_phase in LOCAL_SYNC_SUBSTEPS:
            return LOCAL_WEIGHT_STAGE1 * self._local_stage1_fraction
        if self.sync_phase == "extract":
            stage2 = self._local_stage2_fraction
            if self.files_matched <= 0 and stage2 == 0.0:
                return LOCAL_WEIGHT_STAGE1
            return LOCAL_WEIGHT_STAGE1 + LOCAL_WEIGHT_STAGE2 * stage2
        return LOCAL_WEIGHT_STAGE1

    @property
    def local_overall_percent(self) -> int:
        return int(round(min(1.0, max(0.0, self.local_overall_fraction)) * 100))

    def complete_sync_substep(self, substep: str) -> None:
        if substep not in self.sync_substeps_completed:
            self.sync_substeps_completed.append(substep)

    def local_status_text(self, *, max_file: int = 40) -> str:
        if self.sync_phase == "done":
            return "Complete"
        if self.sync_phase in LOCAL_SYNC_SUBSTEPS:
            label = _SYNC_PHASE_LABELS.get(self.sync_phase, self.sync_phase)
            return f"Stage 1 · {label}…"
        if self.sync_phase == "extract":
            parts = ["Stage 2 · Extracting ZIPs"]
            if self.files_matched > 0:
                done = self.files_extracted + self.files_failed
                parts.append(f"{done}/{self.files_matched}")
            if self.current_file:
                file = self.current_file[:max_file]
                if len(self.current_file) > max_file:
                    file += "…"
                parts.append(file)
            return " · ".join(parts)
        return self.status_text(max_file=max_file)

    def begin_current_file(self, name: str) -> None:
        self.current_file_name = name
        self.current_file_details.clear()

    def push_current_detail(self, line: str) -> None:
        if not self.current_file_name:
            return
        text = (line or "").strip() or "·"
        self.current_file_details.append(text)

    def finish_current_file(self, name: str, outcome: str) -> None:
        """Record a one-line result for a completed file and clear live details."""
        self.file_history.append((name, outcome))
        self.current_file_name = ""
        self.current_file_details.clear()

    def download_activity_text(self) -> str:
        """Render history (compact) + current file (verbose details)."""
        lines: list[str] = []
        for fname, outcome in self.file_history:
            lines.append(f"{fname} — {outcome}")
        if self.current_file_name:
            lines.append(f"Now: {self.current_file_name}")
            for detail in self.current_file_details:
                lines.append(f"  {detail}")
        return "\n".join(lines)

    def status_text(self, *, max_subject: int = 60, max_file: int = 40) -> str:
        stage_label = self.stage.capitalize()
        parts = [f"Stage: {stage_label}"]
        if self.stage == "filter" and self.filter_total > 0:
            parts.append(f"Classifying {self.filter_done}/{self.filter_total}")
        if self.current_subject:
            subj = self.current_subject[:max_subject]
            if len(self.current_subject) > max_subject:
                subj += "…"
            parts.append(f'Mail: "{subj}"')
        if self.current_file:
            file = self.current_file[:max_file]
            if len(self.current_file) > max_file:
                file += "…"
            parts.append(f"File: {file}")
        return " — ".join(parts)


DownloadProgress = PipelineProgress
