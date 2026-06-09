"""Ingestion run logging to warehouse DB and log files."""

from __future__ import annotations

import json
import sqlite3
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from services.ingestion.config import DEFAULT_LOGS_DIR
from services.ingestion.warehouse.connection import utc_now_iso


@dataclass
class FileLoadStats:
    message_id: str
    report_no: str
    broker_code: str | None
    registrar: str
    local_path: str | None = None
    from_date: str | None = None
    to_date: str | None = None
    rows_read: int = 0
    rows_inserted: int = 0
    rows_updated: int = 0
    rows_skipped: int = 0
    errors: int = 0


@dataclass
class RunLogger:
    conn: sqlite3.Connection
    logs_dir: Path = DEFAULT_LOGS_DIR
    run_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    stage: int | None = None
    trigger_mode: str = "auto"
    started_at: str = field(default_factory=utc_now_iso)
    _log_path: Path | None = field(default=None, init=False)
    _file_stats: list[FileLoadStats] = field(default_factory=list, init=False)
    _conflict_count: int = field(default=0, init=False)

    def __post_init__(self) -> None:
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        self._log_path = self.logs_dir / f"run_{self.run_id}.log"
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO ingestion_runs (run_id, stage, status, started_at, trigger_mode)
                VALUES (?, ?, 'running', ?, ?)
                """,
                (self.run_id, self.stage, self.started_at, self.trigger_mode),
            )

    def _write_file(self, level: str, message: str) -> None:
        if self._log_path is None:
            return
        line = f"[{utc_now_iso()}] {level}: {message}\n"
        with self._log_path.open("a", encoding="utf-8") as handle:
            handle.write(line)

    def log(self, level: str, message: str, context: dict[str, Any] | None = None) -> None:
        self._write_file(level, message)
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO ingestion_run_events (run_id, level, message, context_json)
                VALUES (?, ?, ?, ?)
                """,
                (
                    self.run_id,
                    level,
                    message,
                    json.dumps(context) if context else None,
                ),
            )

    def info(self, message: str, **context: Any) -> None:
        self.log("INFO", message, context or None)

    def warn(self, message: str, **context: Any) -> None:
        self.log("WARN", message, context or None)

    def error(self, message: str, **context: Any) -> None:
        self.log("ERROR", message, context or None)

    def record_file(self, stats: FileLoadStats) -> None:
        self._file_stats.append(stats)
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO ingestion_run_files (
                    run_id, message_id, report_no, broker_code, registrar,
                    local_path, from_date, to_date,
                    rows_read, rows_inserted, rows_updated, rows_skipped, errors
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    self.run_id,
                    stats.message_id,
                    stats.report_no,
                    stats.broker_code,
                    stats.registrar,
                    stats.local_path,
                    stats.from_date,
                    stats.to_date,
                    stats.rows_read,
                    stats.rows_inserted,
                    stats.rows_updated,
                    stats.rows_skipped,
                    stats.errors,
                ),
            )

    def mark_ingested_file(
        self,
        *,
        message_id: str,
        registrar: str,
        broker_code: str | None,
        report_no: str,
        stage: int,
        local_path: str | None,
        from_date: str | None,
        to_date: str | None,
    ) -> None:
        with self.conn:
            self.conn.execute(
                """
                INSERT OR IGNORE INTO ingested_source_files (
                    message_id, registrar, broker_code, report_no, stage, run_id,
                    local_path, from_date, to_date
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    message_id,
                    registrar,
                    broker_code,
                    report_no,
                    stage,
                    self.run_id,
                    local_path,
                    from_date,
                    to_date,
                ),
            )

    def add_conflicts(self, count: int) -> None:
        self._conflict_count += count

    def finish(self, status: str = "success", summary: dict[str, Any] | None = None) -> dict[str, Any]:
        finished_at = utc_now_iso()
        payload = summary or {}
        payload.setdefault("files_processed", len(self._file_stats))
        payload.setdefault("conflicts", self._conflict_count)
        with self.conn:
            self.conn.execute(
                """
                UPDATE ingestion_runs
                SET status = ?, finished_at = ?, summary_json = ?
                WHERE run_id = ?
                """,
                (status, finished_at, json.dumps(payload), self.run_id),
            )
        self.info(f"Run finished: status={status}", **payload)
        return payload

    @property
    def log_path(self) -> Path:
        assert self._log_path is not None
        return self._log_path
