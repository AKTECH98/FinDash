"""Warehouse staged ingestion."""

from services.ingestion.config import (
    DEFAULT_DOWNLOADS_ROOT,
    DEFAULT_KFINTECH_SCHEME_MASTER,
    DEFAULT_LOGS_DIR,
    DEFAULT_REPORTS_DB,
    DEFAULT_WAREHOUSE_DB,
)
from services.ingestion.pipeline.config import OrchestratorConfig, RunSummary
from services.ingestion.pipeline.orchestrator import run_ingestion
from services.ingestion.warehouse.connection import connect, ensure_schema, utc_now_iso
from services.ingestion.warehouse.models import AmcRow, SchemeRow
from services.ingestion.warehouse.scheme_store import replace_registrar_data

__all__ = [
    "AmcRow",
    "DEFAULT_DOWNLOADS_ROOT",
    "DEFAULT_KFINTECH_SCHEME_MASTER",
    "DEFAULT_LOGS_DIR",
    "DEFAULT_REPORTS_DB",
    "DEFAULT_WAREHOUSE_DB",
    "OrchestratorConfig",
    "RunSummary",
    "SchemeRow",
    "connect",
    "ensure_schema",
    "replace_registrar_data",
    "run_ingestion",
    "utc_now_iso",
]
