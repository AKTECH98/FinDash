"""Background ingestion runner for Streamlit."""

from __future__ import annotations

import threading
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path

from services.ingestion.pipeline.config import OrchestratorConfig, RunSummary
from services.ingestion.pipeline.orchestrator import run_ingestion

from apps.streamlit.shared.db import connect_readonly


@dataclass
class RunState:
    run_id: str | None = None
    status: str = "idle"
    error: str | None = None
    summary: RunSummary | None = None
    thread: threading.Thread | None = field(default=None, repr=False)


def is_running(state: RunState) -> bool:
    return state.status == "running"


def _find_active_run_id(warehouse_db: Path, trigger_mode: str) -> str | None:
    if not warehouse_db.is_file():
        return None
    conn = connect_readonly(warehouse_db)
    try:
        row = conn.execute(
            """
            SELECT run_id FROM ingestion_runs
            WHERE status = 'running' AND trigger_mode = ?
            ORDER BY started_at DESC
            LIMIT 1
            """,
            (trigger_mode,),
        ).fetchone()
        return row["run_id"] if row else None
    finally:
        conn.close()


def start_run(config: OrchestratorConfig, state: RunState) -> None:
    if is_running(state):
        raise RuntimeError("An ingestion run is already in progress")

    holder: dict[str, RunSummary | None] = {"summary": None}
    holder_error: dict[str, str | None] = {"error": None}

    def _worker() -> None:
        try:
            holder["summary"] = run_ingestion(config)
        except Exception as exc:
            holder_error["error"] = f"{exc}\n{traceback.format_exc()}"

    thread = threading.Thread(target=_worker, daemon=True)
    state.status = "running"
    state.error = None
    state.summary = None
    state.run_id = None
    state.thread = thread
    thread.start()

    for _ in range(40):
        run_id = _find_active_run_id(config.warehouse_db, config.trigger_mode)
        if run_id:
            state.run_id = run_id
            break
        time.sleep(0.05)


def refresh_state(state: RunState, conn, poll_fn) -> None:
    if state.status != "running":
        return

    if state.run_id:
        progress = poll_fn(conn, state.run_id)
        if progress.status in {"success", "failed"}:
            state.status = progress.status
            if progress.status == "failed" and not state.error:
                state.error = progress.latest_message

    if state.thread and not state.thread.is_alive():
        if state.thread is not None:
            state.thread.join(timeout=0.01)
        if state.status == "running":
            state.status = "success"
