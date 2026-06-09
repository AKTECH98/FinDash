"""Staged ingestion orchestrator."""

from __future__ import annotations

from typing import Any

from services.ingestion.catalog.reports import discover_broker_pairs
from services.ingestion.config import is_valid_broker_code
from services.ingestion.logging.run_logger import RunLogger
from services.ingestion.pipeline.broker_state import ensure_broker, get_sync_state
from services.ingestion.pipeline.config import OrchestratorConfig, RunSummary
from services.ingestion.pipeline.custom import run_custom_ingestion
from services.ingestion.pipeline.stage1 import run_stage1
from services.ingestion.pipeline.stage2 import run_stage2_broker
from services.ingestion.pipeline.stage3 import run_stage3_broker
from services.ingestion.warehouse.connection import connect, ensure_schema


def _run_kind_metadata(config: OrchestratorConfig) -> dict[str, Any]:
    if config.message_ids:
        return {
            "run_kind": "custom",
            "run_kind_label": "Custom selection",
            "message_id_count": len(config.message_ids),
        }
    stages = config.effective_stages()
    if stages is None:
        return {"run_kind": "full_auto", "run_kind_label": "Full (auto)"}
    sorted_stages = sorted(stages)
    if len(sorted_stages) == 1:
        return {
            "run_kind": f"stage_{sorted_stages[0]}",
            "run_kind_label": f"Stage {sorted_stages[0]}",
            "stages": sorted_stages,
        }
    label = "Stages " + ", ".join(str(s) for s in sorted_stages)
    return {"run_kind": "multi_stage", "run_kind_label": label, "stages": sorted_stages}


def _finish_summary(config: OrchestratorConfig, summary: RunSummary, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "stage1_ran": summary.stage1_ran,
        "brokers_processed": summary.brokers_processed,
        "conflicts": summary.conflicts,
    }
    payload.update(_run_kind_metadata(config))
    if extra:
        payload.update(extra)
    return payload

def _filter_broker_pairs(
    broker_pairs: list[tuple[str, str]],
    config: OrchestratorConfig,
) -> list[tuple[str, str]]:
    allowed = config.effective_brokers()
    if allowed:
        broker_pairs = [(reg, br) for reg, br in broker_pairs if br in allowed]
    if config.registrar:
        broker_pairs = [(reg, br) for reg, br in broker_pairs if reg == config.registrar]
    return broker_pairs


def _run_broker_stages(
    conn,
    config: OrchestratorConfig,
    logger: RunLogger,
    summary: RunSummary,
    registrar: str,
    broker_code: str,
    stages: tuple[int, ...] | None,
) -> None:
    state = get_sync_state(conn, registrar, broker_code)

    if stages is None:
        if state["stage2_completed_at"] is None:
            run_stage2_broker(conn, config, logger, registrar, broker_code, summary)
            state = get_sync_state(conn, registrar, broker_code)
        if state["stage2_completed_at"] is not None:
            run_stage3_broker(conn, config, logger, registrar, broker_code, summary)
        return

    for stage_num in stages:
        if stage_num == 1:
            continue
        if stage_num == 2:
            run_stage2_broker(conn, config, logger, registrar, broker_code, summary)
            state = get_sync_state(conn, registrar, broker_code)
        elif stage_num == 3:
            if state["stage2_completed_at"]:
                run_stage3_broker(conn, config, logger, registrar, broker_code, summary)
            else:
                logger.warn(
                    f"Skipping stage 3 for {registrar}/{broker_code}: stage 2 not completed"
                )


def run_ingestion(config: OrchestratorConfig | None = None) -> RunSummary:
    config = config or OrchestratorConfig()
    conn = connect(config.warehouse_db)
    ensure_schema(conn)

    summary = RunSummary()
    logger = RunLogger(conn=conn, stage=config.stage, trigger_mode=config.trigger_mode)
    summary.run_id = logger.run_id

    try:
        stages = config.effective_stages()
        run_stage1_enabled = stages is None or 1 in stages

        if run_stage1_enabled:
            run_stage1(conn, config, logger, summary)

        if config.message_ids:
            run_custom_ingestion(conn, config, logger, summary)
        else:
            broker_pairs = _filter_broker_pairs(
                discover_broker_pairs(config.reports_db),
                config,
            )
            total = len(broker_pairs)

            for index, (registrar, broker_code) in enumerate(broker_pairs, start=1):
                if not is_valid_broker_code(broker_code):
                    continue
                ensure_broker(conn, registrar, broker_code)

                if stages is not None and not any(s in stages for s in (2, 3)):
                    continue

                logger.info(
                    "Broker start",
                    registrar=registrar,
                    broker_code=broker_code,
                    index=index,
                    total=total,
                )

                _run_broker_stages(conn, config, logger, summary, registrar, broker_code, stages)

                logger.info(
                    "Broker done",
                    registrar=registrar,
                    broker_code=broker_code,
                    index=index,
                    total=total,
                )

        logger.finish("success", _finish_summary(config, summary))
    except Exception as exc:
        logger.error(f"Run failed: {exc}")
        logger.finish("failed", _finish_summary(config, summary, {"error": str(exc)}))
        raise
    finally:
        conn.close()

    return summary
