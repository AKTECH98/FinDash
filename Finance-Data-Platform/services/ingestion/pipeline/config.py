"""Pipeline configuration and run summary."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from services.ingestion.config import (
    DEFAULT_DOWNLOADS_ROOT,
    DEFAULT_KFINTECH_SCHEME_MASTER,
    DEFAULT_REPORTS_DB,
    DEFAULT_WAREHOUSE_DB,
)


@dataclass
class OrchestratorConfig:
    warehouse_db: Path = DEFAULT_WAREHOUSE_DB
    reports_db: Path = DEFAULT_REPORTS_DB
    downloads_root: Path = DEFAULT_DOWNLOADS_ROOT
    kfintech_scheme_master: Path = DEFAULT_KFINTECH_SCHEME_MASTER
    broker: str | None = None
    brokers: tuple[str, ...] | None = None
    registrar: str | None = None
    stage: int | None = None
    stages: tuple[int, ...] | None = None
    message_ids: frozenset[str] | None = None
    report_nos: tuple[str, ...] | None = None
    strict: bool = False
    trigger_mode: str = "auto"

    def effective_brokers(self) -> frozenset[str] | None:
        codes: set[str] = set()
        if self.broker:
            codes.add(self.broker)
        if self.brokers:
            codes.update(self.brokers)
        return frozenset(codes) if codes else None

    def effective_stages(self) -> tuple[int, ...] | None:
        if self.stages is not None:
            return self.stages
        if self.stage is not None:
            return (self.stage,)
        return None


@dataclass
class RunSummary:
    run_id: str | None = None
    stage1_ran: bool = False
    brokers_processed: list[str] = field(default_factory=list)
    conflicts: int = 0
    messages: list[str] = field(default_factory=list)
