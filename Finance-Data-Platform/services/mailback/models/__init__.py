"""Typed models for mailback manifests and pipeline stages."""

from services.mailback.models.run_manifest import (
    RunManifest,
    build_failed_manifest,
    generate_run_id,
    load_run_manifest,
    load_run_manifest_with_raw,
    load_run_manifests,
    manifest_from_dict,
    manifest_to_dict,
    manifest_to_run_summary,
    manifest_write_payload,
    persist_failed_local_manifest,
    run_summary_to_manifest,
    write_manifest_local,
)
from services.mailback.models.stage_result import StageResult, metrics_from_progress

__all__ = [
    "RunManifest",
    "StageResult",
    "build_failed_manifest",
    "generate_run_id",
    "load_run_manifest",
    "load_run_manifest_with_raw",
    "load_run_manifests",
    "manifest_from_dict",
    "manifest_to_dict",
    "manifest_to_run_summary",
    "manifest_write_payload",
    "metrics_from_progress",
    "persist_failed_local_manifest",
    "run_summary_to_manifest",
    "write_manifest_local",
]
