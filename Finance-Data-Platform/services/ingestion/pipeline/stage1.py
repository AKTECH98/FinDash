"""Stage 1: scheme master loads."""

from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path

from services.ingestion.config import REGISTRAR_CAMS, REGISTRAR_KFINTECH
from services.ingestion.loaders.cams.scheme_master import load_cams_wbr39
from services.ingestion.loaders.kfintech.scheme_master import load_kfintech_scheme_master
from services.ingestion.logging.run_logger import RunLogger
from services.ingestion.pipeline.config import OrchestratorConfig, RunSummary
from services.ingestion.warehouse.connection import utc_now_iso
from services.ingestion.warehouse.scheme_store import replace_registrar_data


def _file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _latest_wbr39_message_id(reports_db: Path) -> str | None:
    conn = sqlite3.connect(reports_db)
    try:
        row = conn.execute(
            """
            SELECT rm.message_id
            FROM report_metadata rm
            JOIN messages msg ON msg.message_id = rm.message_id
            WHERE rm.report_no = 'WBR39' AND msg.deleted = 0
            ORDER BY msg.mail_received_at DESC
            LIMIT 1
            """
        ).fetchone()
        return row[0] if row else None
    finally:
        conn.close()


def run_stage1(
    conn: sqlite3.Connection,
    config: OrchestratorConfig,
    logger: RunLogger,
    summary: RunSummary,
) -> bool:
    ran = False

    latest_wbr39 = _latest_wbr39_message_id(config.reports_db)
    watermark = conn.execute(
        """
        SELECT source_message_id FROM scheme_source_watermarks
        WHERE registrar = ? AND source_kind = ?
        """,
        (REGISTRAR_CAMS, "WBR39"),
    ).fetchone()
    schemes_empty = conn.execute(
        "SELECT COUNT(*) FROM schemes WHERE registrar = ?", (REGISTRAR_CAMS,)
    ).fetchone()[0] == 0

    if schemes_empty or (latest_wbr39 and (watermark is None or watermark[0] != latest_wbr39)):
        cams = load_cams_wbr39(config.reports_db, config.downloads_root)
        replace_registrar_data(conn, REGISTRAR_CAMS, cams.amc_rows, cams.scheme_rows)
        ts = utc_now_iso()
        conn.execute(
            """
            INSERT INTO scheme_source_watermarks (
                registrar, source_kind, source_message_id, loaded_at
            ) VALUES (?, ?, ?, ?)
            ON CONFLICT(registrar, source_kind) DO UPDATE SET
                source_message_id = excluded.source_message_id,
                loaded_at = excluded.loaded_at
            """,
            (REGISTRAR_CAMS, "WBR39", latest_wbr39, ts),
        )
        conn.commit()
        logger.info(
            f"Stage 1 CAMS: loaded {len(cams.amc_rows)} AMCs, {len(cams.scheme_rows)} schemes",
            source=str(cams.source_path),
        )
        ran = True
        summary.stage1_ran = True
    else:
        logger.info("Stage 1 CAMS: skipped (WBR39 unchanged)")

    path = config.kfintech_scheme_master
    if not path.is_file():
        logger.warn(
            "Stage 1 KFINTECH: skipped (scheme master file not found)",
            source=str(path),
        )
    else:
        path_hash = _file_hash(path)
        kf_watermark = conn.execute(
            """
            SELECT source_path_hash FROM scheme_source_watermarks
            WHERE registrar = ? AND source_kind = ?
            """,
            (REGISTRAR_KFINTECH, "SCHEME_MASTER"),
        ).fetchone()
        kf_empty = conn.execute(
            "SELECT COUNT(*) FROM schemes WHERE registrar = ?", (REGISTRAR_KFINTECH,)
        ).fetchone()[0] == 0

        if kf_empty or (kf_watermark is None or kf_watermark[0] != path_hash):
            kfin = load_kfintech_scheme_master(path)
            replace_registrar_data(conn, REGISTRAR_KFINTECH, kfin.amc_rows, kfin.scheme_rows)
            ts = utc_now_iso()
            conn.execute(
                """
                INSERT INTO scheme_source_watermarks (
                    registrar, source_kind, source_path_hash, loaded_at
                ) VALUES (?, ?, ?, ?)
                ON CONFLICT(registrar, source_kind) DO UPDATE SET
                    source_path_hash = excluded.source_path_hash,
                    loaded_at = excluded.loaded_at
                """,
                (REGISTRAR_KFINTECH, "SCHEME_MASTER", path_hash, ts),
            )
            conn.commit()
            logger.info(
                f"Stage 1 KFINTECH: loaded {len(kfin.amc_rows)} AMCs, {len(kfin.scheme_rows)} schemes",
                source=str(path),
            )
            ran = True
            summary.stage1_ran = True
        else:
            logger.info("Stage 1 KFINTECH: skipped (scheme master unchanged)")

    return ran
