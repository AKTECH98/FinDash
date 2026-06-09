"""Extract password-protected ZIPs after S3 sync (local pipeline)."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from services.mailback.config import DB_PATH, DOWNLOAD_DIR
from services.mailback.extractor import ZipExtractor, load_zip_passwords
from services.mailback.pipeline.context import PipelineContext
from services.mailback.pipeline.progress import PipelineProgress
from services.mailback.storage import status as dl_status
from services.mailback.storage.paths import relativize_download_path, resolve_download_path
from services.mailback.storage.broker_code_extract import extract_broker_code_from_paths
from services.mailback.storage.report_date_extract import extract_date_range_from_paths
from services.mailback.storage.report_database import ReportDB
from services.mailback.storage.sidecar_ingest import ingest_sidecar_to_db, record_extract_failure
from services.mailback.storage.zip_sidecar import read_sidecar

logger = logging.getLogger(__name__)


_ZIP_MAGIC = b"PK\x03\x04"


def _looks_like_zip(path: Path) -> bool:
    if path.suffix.lower() == ".zip":
        return True
    try:
        with path.open("rb") as f:
            return f.read(4) == _ZIP_MAGIC
    except OSError:
        return False


def _iter_zip_files(download_root: Path) -> list[Path]:
    """ZIPs by extension or PK header (legacy KFintech link names without .zip)."""
    zips: list[Path] = []
    for path in sorted(download_root.rglob("*")):
        if not path.is_file():
            continue
        if path.name.endswith(".tmp") or path.name.endswith(".meta.json"):
            continue
        if _looks_like_zip(path):
            zips.append(path)
    return zips


def _iter_non_zip_sidecars(download_root: Path) -> list[tuple[Path, Path, dict]]:
    """Yield (data_file, sidecar_path, sidecar_dict) for non-ZIP files with sidecars."""
    items: list[tuple[Path, Path, dict]] = []
    for sidecar_path in sorted(download_root.rglob("*.meta.json")):
        if sidecar_path.name.endswith(".zip.meta.json"):
            continue
        data_path = Path(str(sidecar_path)[: -len(".meta.json")])
        if not data_path.is_file() or _looks_like_zip(data_path):
            continue
        try:
            data = json.loads(sidecar_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        if isinstance(data, dict):
            items.append((data_path, sidecar_path, data))
    return items


def _is_extracted(db: ReportDB, message_id: str) -> bool:
    state = db.get_message_download_state(message_id)
    if not state:
        return False
    return (state.get("download_status") or "").lower() == dl_status.EXTRACTED


def _is_terminal_non_zip(db: ReportDB, message_id: str) -> bool:
    state = db.get_message_download_state(message_id)
    if not state:
        return False
    status = (state.get("download_status") or "").lower()
    return status in (dl_status.EXTRACTED, dl_status.FAILED)


class ExtractStage:
    def run(self, ctx: PipelineContext) -> None:
        logger.info("STEP · Extract ZIPs locally")
        download_root = Path(DOWNLOAD_DIR).resolve()
        progress = PipelineProgress(stage="process", sync_phase="extract")
        ctx.progress = progress
        ctx.emit_progress(progress)

        if not download_root.exists():
            logger.info("No download directory at %s", download_root)
            progress.sync_phase = "done"
            progress.stage = "done"
            ctx.emit_progress(progress)
            return

        passwords = load_zip_passwords()
        extractor = ZipExtractor(passwords=passwords)
        zips = _iter_zip_files(download_root)

        if not zips:
            logger.info("No ZIP files to extract")
        else:
            progress.files_matched = len(zips)
            ctx.emit_progress(progress)

        extracted_count = 0
        failed = 0

        with ReportDB(DB_PATH) as db:
            for zip_path in zips:
                rel_zip = relativize_download_path(str(zip_path))
                progress.current_file = zip_path.name
                progress.begin_current_file(zip_path.name)
                progress.push_current_detail("Extracting ZIP…")
                ctx.emit_progress(progress)

                result = extractor.extract(str(zip_path))
                if not result.ok:
                    sidecar = read_sidecar(zip_path)
                    if sidecar:
                        message_id = (sidecar.get("message_id") or "").strip()
                        if message_id and not _is_extracted(db, message_id):
                            record_extract_failure(
                                db,
                                sidecar,
                                file_rel=rel_zip,
                                error=result.error or "extract failed",
                                error_code=result.error_code or "corrupt",
                            )
                    progress.files_failed += 1
                    progress.finish_current_file(zip_path.name, "failed extract")
                    failed += 1
                    ctx.emit_progress(progress)
                    continue

                rel_members = [relativize_download_path(p) for p in result.members]

                sidecar = read_sidecar(zip_path)
                message_id = None
                if sidecar:
                    message_id = ingest_sidecar_to_db(db, sidecar)
                if not message_id:
                    message_id = db.find_message_id_for_zip_rel(rel_zip)
                if message_id:
                    db.finalize_local_extract(message_id, rel_zip, rel_members)
                    abs_paths = [resolve_download_path(p) for p in rel_members]
                    report_no = db.get_report_no(message_id)
                    broker_code = extract_broker_code_from_paths(
                        abs_paths,
                        report_no_hint=report_no,
                    )
                    if broker_code:
                        db.set_broker_code(message_id, broker_code)
                    existing_from, existing_to = db.get_report_dates(message_id)
                    if not existing_from or not existing_to:
                        from_date, to_date = extract_date_range_from_paths(
                            abs_paths,
                            report_no_hint=report_no,
                        )
                        if from_date or to_date:
                            db.set_report_dates(message_id, from_date, to_date)
                else:
                    logger.warning(
                        "No reports.db row for ZIP %s; files extracted on disk only",
                        rel_zip,
                    )

                try:
                    zip_path.unlink()
                except OSError as exc:
                    logger.error("Could not delete ZIP %s: %s", zip_path, exc)
                    progress.files_failed += 1
                    progress.finish_current_file(zip_path.name, "failed delete")
                    failed += 1
                    ctx.emit_progress(progress)
                    continue

                progress.files_extracted += 1
                extracted_count += 1
                progress.finish_current_file(zip_path.name, "success")
                ctx.emit_progress(progress)

            for data_path, _sidecar_path, sidecar in _iter_non_zip_sidecars(download_root):
                message_id = (sidecar.get("message_id") or "").strip()
                if not message_id or _is_terminal_non_zip(db, message_id):
                    continue
                rel_path = relativize_download_path(str(data_path))
                progress.current_file = data_path.name
                progress.begin_current_file(data_path.name)
                progress.push_current_detail("Non-ZIP attachment — recording failure")
                ctx.emit_progress(progress)
                record_extract_failure(
                    db,
                    sidecar,
                    file_rel=rel_path,
                    error="ExtractStage only processes ZIP archives",
                    error_code="non_zip_attachment",
                )
                progress.files_failed += 1
                progress.finish_current_file(data_path.name, "failed extract")
                failed += 1
                ctx.emit_progress(progress)

        progress.stage = "done"
        progress.sync_phase = "done"
        progress.current_file = ""
        ctx.emit_progress(progress)
        logger.info(
            "Extract complete: %s extracted, %s failed",
            extracted_count,
            failed,
        )
