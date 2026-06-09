"""
run_etl.py — Two-stage per-ARN ETL orchestrator.

Uses reports.db metadata + etl_ingested_files ledger for incremental loads.

Usage:
  PYTHONPATH=. .venv/bin/python -m backend.etl.run_etl
  PYTHONPATH=. .venv/bin/python -m backend.etl.run_etl --dry-run
  PYTHONPATH=. .venv/bin/python -m backend.etl.run_etl --force
  PYTHONPATH=. .venv/bin/python -m backend.etl.run_etl --registrar CAMS
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.etl.etl_config import CAMS_DIR, KFINTECH_DIR, WAREHOUSE_DB
from backend.etl.file_catalog import build_catalog
from backend.etl.ingestion_plan import (
    PlannedFile,
    build_ingestion_plan,
    build_plan_summaries,
)
from backend.etl.warehouse_db import (
    get_connection,
    init_schema,
    upsert_scheme_master,
    upsert_client_master,
    upsert_portfolios,
    upsert_aum_snapshots,
    upsert_transactions,
    upsert_sip_register,
    insert_capital_gains,
    start_etl_run,
    finish_etl_run,
    load_ingested_keys,
    load_known_arns_by_registrar,
    record_ingested_file,
    backfill_client_identity,
    remap_g_client_uids_to_pan,
    backfill_broker_codes,
)
from backend.etl.parsers.cams_parser import (
    detect_cams_report_type,
    parse_r2_transactions,
    parse_portfolio,
    parse_r22_aum,
    parse_r39_scheme_master,
    parse_r49_sip,
)
from backend.etl.parsers.kfintech_parser import (
    detect_kfintech_report_type,
    parse_mfsd201_transactions,
    parse_mfsd203_portfolio,
    parse_mfsd211_client_master,
    parse_mfsd243_sip,
    parse_mfsd307_capital_gains,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
)
logger = logging.getLogger("etl")


def _ingest_cams_file(conn, path: Path, rtype: str) -> int:
    if rtype == "R2":
        rows = parse_r2_transactions(path)
        return upsert_transactions(conn, rows)
    if rtype in ("R4", "R9"):
        result = parse_portfolio(path)
        n1 = upsert_portfolios(conn, result["portfolios"])
        n2 = upsert_client_master(conn, result["clients"])
        return n1 + n2
    if rtype == "R22":
        return upsert_aum_snapshots(conn, parse_r22_aum(path))
    if rtype == "R39":
        return upsert_scheme_master(conn, parse_r39_scheme_master(path))
    if rtype == "R49":
        return upsert_sip_register(conn, parse_r49_sip(path))
    return 0


def _ingest_kfintech_file(conn, path: Path, rtype: str) -> int:
    if rtype == "MFSD201":
        return upsert_transactions(conn, parse_mfsd201_transactions(path))
    if rtype == "MFSD203":
        result = parse_mfsd203_portfolio(path)
        n1 = upsert_portfolios(conn, result["portfolios"])
        n2 = upsert_aum_snapshots(conn, result["aum_snapshots"])
        n3 = upsert_client_master(conn, result["clients"])
        return n1 + n2 + n3
    if rtype == "MFSD211":
        result = parse_mfsd211_client_master(path)
        return upsert_portfolios(conn, result["portfolios"]) + upsert_client_master(
            conn, result["clients"]
        )
    if rtype in ("MFSD243", "MFSD313"):
        return upsert_sip_register(conn, parse_mfsd243_sip(path))
    if rtype == "MFSD307":
        return insert_capital_gains(conn, parse_mfsd307_capital_gains(path))
    if rtype == "MFSD310":
        result = parse_mfsd203_portfolio(path)
        n1 = upsert_portfolios(conn, result["portfolios"])
        n2 = upsert_aum_snapshots(conn, result["aum_snapshots"])
        n3 = upsert_client_master(conn, result["clients"])
        return n1 + n2 + n3
    if rtype == "MFSD311":
        result = parse_mfsd211_client_master(path)
        return upsert_portfolios(conn, result["portfolios"]) + upsert_client_master(
            conn, result["clients"]
        )
    return 0


def _process_planned(
    conn,
    planned: PlannedFile,
    run_id: int,
) -> tuple[int, str]:
    rec = planned.record
    path = rec.path
    if rec.registrar == "CAMS":
        rtype = rec.parser_type or detect_cams_report_type(path)
        if not rtype:
            raise ValueError(f"Unknown CAMS file type: {path.name}")
        n = _ingest_cams_file(conn, path, rtype)
        detail = f"CAMS {rtype} [{planned.ingest_phase}] {path.name}: {n} rows"
    else:
        rtype = rec.parser_type or detect_kfintech_report_type(path)
        if not rtype:
            raise ValueError(f"Unknown KFintech file type: {path.name}")
        n = _ingest_kfintech_file(conn, path, rtype)
        detail = f"KFT {rtype} [{planned.ingest_phase}] {path.name}: {n} rows"

    record_ingested_file(
        conn,
        registrar=rec.registrar,
        report_no=rec.report_no,
        file_path=rec.relative_path,
        checksum=rec.checksum,
        byte_size=rec.byte_size,
        from_date=rec.from_date,
        to_date=rec.to_date,
        sort_date=rec.sort_date,
        date_source=rec.date_source,
        ingest_phase=planned.ingest_phase,
        etl_run_id=run_id,
        rows_affected=n,
    )
    return n, detail


def run_etl(
    *,
    dry_run: bool = False,
    force: bool = False,
    registrar: str | None = None,
) -> dict:
    t0 = time.time()
    logger.info("=" * 60)
    logger.info("Financial Dashboard ETL — two-stage per-ARN ingest")
    logger.info("Warehouse DB: %s", WAREHOUSE_DB)
    logger.info("CAMS dir:     %s", CAMS_DIR)
    logger.info("KFintech dir: %s", KFINTECH_DIR)
    if dry_run:
        logger.info("DRY RUN — no data will be written")
    if force:
        logger.info("FORCE — re-ingest all files")
    logger.info("=" * 60)

    conn = get_connection(WAREHOUSE_DB)
    init_schema(conn)
    run_id = start_etl_run(conn) if not dry_run else 0

    ingested_keys: set[tuple[str, str, str]] = (
        set() if force else load_ingested_keys(conn)
    )

    catalog = build_catalog(conn)
    known_arns = load_known_arns_by_registrar(conn)
    for reg, arns in known_arns.items():
        if arns:
            logger.info("Known ARNs (%s): %s", reg, ", ".join(sorted(arns)))

    plan = build_ingestion_plan(
        catalog,
        ingested_keys,
        registrar_filter=registrar,
        known_arns=known_arns,
    )
    skipped = max(0, len(catalog) - len(plan))

    logger.info("Catalog %d files → plan %d to process (%d already ingested)",
                len(catalog), len(plan), max(0, len(catalog) - len(plan)))

    summaries = build_plan_summaries(
        catalog,
        ingested_keys,
        registrar_filter=registrar,
        known_arns=known_arns,
    )
    for s in summaries:
        if s.stage == "bootstrap":
            gate = "OK" if s.gate_ok else f"BLOCKED (missing {', '.join(s.missing_reports)})"
            logger.info(
                "  ARN %s [%s] bootstrap — stage1=%d stage2=%d %s",
                s.broker_code,
                s.registrar,
                s.stage1_files,
                s.stage2_files,
                gate,
            )
        else:
            logger.info(
                "  ARN %s [%s] update — stage2=%d files",
                s.broker_code,
                s.registrar,
                s.stage2_files,
            )

    if dry_run:
        for pf in plan:
            rec = pf.record
            logger.info(
                "  [%s] %s %s arn=%s %s sort=%s src=%s %s",
                pf.ingest_phase,
                rec.registrar,
                pf.report_no,
                rec.broker_code or "-",
                rec.filename,
                rec.sort_date or "-",
                rec.date_source,
                f"({rec.from_date}..{rec.to_date})" if rec.from_date or rec.to_date else "",
            )
        elapsed = round(time.time() - t0, 1)
        return {
            "status": "dry_run",
            "run_id": None,
            "files_processed": 0,
            "files_planned": len(plan),
            "files_skipped": max(0, len(catalog) - len(plan)),
            "rows_inserted": 0,
            "elapsed_seconds": elapsed,
            "errors": [],
        }

    total_files = 0
    total_rows = 0
    errors: list[str] = []
    details: list[str] = []

    for pf in plan:
        try:
            n, detail = _process_planned(conn, pf, run_id)
            total_files += 1
            total_rows += n
            details.append(detail)
            logger.info(detail)
        except Exception as exc:
            msg = f"ERROR {pf.record.filename}: {exc}"
            logger.error(msg)
            errors.append(msg)

    elapsed = round(time.time() - t0, 1)
    status = "error" if errors else "success"
    detail_str = "\n".join(details)
    if skipped:
        detail_str = f"(skipped {skipped} unchanged files)\n" + detail_str

    backfill_broker_codes(get_connection(WAREHOUSE_DB))

    conn_bf = get_connection(WAREHOUSE_DB)
    try:
        backfill_client_identity(conn_bf)
        remap_g_client_uids_to_pan(conn_bf)
    finally:
        conn_bf.close()

    conn2 = get_connection(WAREHOUSE_DB)
    finish_etl_run(
        conn2, run_id, status, total_files, total_rows,
        "\n".join(errors), detail_str,
    )
    conn2.close()
    conn.close()

    summary = {
        "status": status,
        "run_id": run_id,
        "files_processed": total_files,
        "files_planned": len(plan),
        "files_skipped": max(0, len(catalog) - len(plan)),
        "rows_inserted": total_rows,
        "elapsed_seconds": elapsed,
        "errors": errors,
    }
    logger.info("=" * 60)
    logger.info(
        "ETL complete — status=%s processed=%d planned=%d rows=%d elapsed=%ss",
        status, total_files, len(plan), total_rows, elapsed,
    )
    logger.info("=" * 60)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="FinDash warehouse ETL")
    parser.add_argument("--dry-run", action="store_true", help="Print ingest plan only")
    parser.add_argument("--force", action="store_true", help="Re-ingest all files")
    parser.add_argument(
        "--registrar",
        choices=["CAMS", "KFINTECH"],
        default=None,
        help="Limit to one registrar",
    )
    args = parser.parse_args()
    result = run_etl(
        dry_run=args.dry_run,
        force=args.force,
        registrar=args.registrar,
    )
    if result["status"] == "dry_run":
        return 0
    return 0 if result["status"] == "success" else 1


if __name__ == "__main__":
    sys.exit(main())
