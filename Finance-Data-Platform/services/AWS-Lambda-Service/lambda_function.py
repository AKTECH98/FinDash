"""
AWS Lambda entry point for the mailback pipeline (Gmail download only).

ZIP extraction is intentionally local-only (scripts/sync_downloads.sh).
S3 catalog tracks delivered files; metadata lives in .zip.meta.json sidecars.
"""

from __future__ import annotations

import json
import logging
import os
import traceback

# Writable paths in Lambda (must be set before services.mailback imports)
os.environ.setdefault("MAILBACK_DOWNLOAD_DIR", "/tmp/downloads")
os.environ.setdefault("MAILBACK_DB_PATH", "/tmp/reports.db")

from services.mailback import build_lambda_pipeline
from services.mailback.aws.run_summary import RunSummary, save_failed_manifest_to_s3, save_to_s3, utc_now_iso
from services.mailback.aws.s3_catalog import S3Catalog
from services.mailback.aws.s3_sync import upload_download_tree
from services.mailback.log_config import configure_logging
from services.mailback.models.run_manifest import build_failed_manifest, generate_run_id

logger = logging.getLogger(__name__)


def lambda_handler(event, context):  # noqa: ARG001
    """EventBridge / manual invoke: Gmail download → upload new files to S3."""
    download_dir = os.environ["MAILBACK_DOWNLOAD_DIR"]
    os.makedirs(download_dir, exist_ok=True)

    run_id = generate_run_id()
    started_at = utc_now_iso()
    current_stage = "lambda_pipeline"
    ctx = None

    try:
        configure_logging()
        catalog = S3Catalog.load()
        current_stage = "gmail_process"
        ctx = build_lambda_pipeline().run(catalog=catalog)

        current_stage = "s3_upload"
        upload_stats = upload_download_tree(download_dir, catalog=catalog)
        summary = ctx.run_summary or RunSummary()
        summary.merge_upload_stats(
            uploaded_total=upload_stats.uploaded_total,
            uploaded_zips=upload_stats.uploaded_zips,
            uploaded_sidecars=upload_stats.uploaded_sidecars,
        )
        if not summary.finished_at:
            summary.finished_at = utc_now_iso()

        save_to_s3(summary, run_id=run_id, started_at=started_at)

        body = {
            "ok": True,
            "run_id": run_id,
            "summary": summary.to_dict(),
        }
        return {
            "statusCode": 200,
            "body": json.dumps(body),
        }
    except Exception as error:
        traceback.print_exc()
        failed_manifest = build_failed_manifest(
            run_id=run_id,
            source="lambda",
            started_at=started_at,
            failed_at=utc_now_iso(),
            error=error,
            stage=current_stage,
            partial_summary=ctx.run_summary if ctx is not None else None,
        )
        try:
            save_failed_manifest_to_s3(failed_manifest)
        except Exception:
            logger.exception("Failed to persist failed run manifest for run_id=%s", run_id)

        return {
            "statusCode": 500,
            "body": json.dumps({
                "ok": False,
                "run_id": run_id,
                "error": str(error),
                "error_type": type(error).__name__,
            }),
        }
