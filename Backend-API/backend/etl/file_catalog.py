"""
file_catalog.py — Build FileRecord catalog from reports.db and extract folders.
"""

from __future__ import annotations

import csv
import hashlib
import logging
import re
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from backend.etl.arn_sniff import sniff_file_record_broker_code
from backend.etl.etl_config import (
    CAMS_DIR,
    CAMS_STAGE_REPORTS,
    DOWNLOADS_DIR,
    KFINTECH_DIR,
    KFINTECH_STAGE1_REPORTS,
    PERIOD_BULK_REPORT_NOS,
    REPORTS_DB,
    CAMS_PARSER_TO_REPORT_NO,
)
from backend.etl.parsers.cams_parser import detect_cams_report_type
from backend.etl.parsers.kfintech_parser import detect_kfintech_report_type

logger = logging.getLogger(__name__)

_DATE_FMTS = ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d")


@dataclass
class FileRecord:
    registrar: str
    report_no: str
    path: Path
    relative_path: str
    filename: str
    from_date: str = ""
    to_date: str = ""
    duration_days: float | None = None
    sort_date: str = ""
    date_source: str = ""
    checksum: str = ""
    byte_size: int = 0
    is_period_bulk: bool = False
    parser_type: str = ""
    broker_code: str = ""

    def ingest_key(self) -> tuple[str, str, str]:
        return (self.registrar, self.relative_path, self.checksum)


def parse_date_str(raw: str) -> str:
    """Parse DD/MM/YYYY (and variants) to ISO YYYY-MM-DD."""
    raw = (raw or "").strip()
    if not raw:
        return ""
    for fmt in _DATE_FMTS:
        try:
            return datetime.strptime(raw, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return ""


def _iso_to_julian(iso: str) -> float | None:
    if not iso:
        return None
    try:
        return datetime.strptime(iso, "%Y-%m-%d").toordinal()
    except ValueError:
        return None


def compute_duration(from_iso: str, to_iso: str) -> float | None:
    j0, j1 = _iso_to_julian(from_iso), _iso_to_julian(to_iso)
    if j0 is None or j1 is None:
        return None
    return float(j1 - j0)


def file_checksum(path: Path) -> tuple[str, int]:
    h = hashlib.sha256()
    size = 0
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
            size += len(chunk)
    return h.hexdigest(), size


def _filename_date_cams(name: str) -> str:
    m = re.match(r"^(\d{2})(\d{2})(\d{4})", name)
    if not m:
        return ""
    d, mo, y = m.groups()
    try:
        return datetime(int(y), int(mo), int(d)).strftime("%Y-%m-%d")
    except ValueError:
        return ""


def _report_no_from_cams_filename(name: str, parser_type: str) -> str:
    m = re.search(r"(R\d+)\.dbf$", name, re.I)
    if m:
        code = m.group(1).upper()
        return f"WB{code}" if not code.startswith("WB") else code
    return CAMS_PARSER_TO_REPORT_NO.get(parser_type, parser_type or "UNKNOWN")


def _report_no_from_kfintech(name: str, parser_type: str) -> str:
    upper = name.upper()
    for prefix in (
        "MFSD201", "MFSD203", "MFSD211", "MFSD243",
        "MFSD307", "MFSD310", "MFSD311", "MFSD313",
    ):
        if upper.startswith(prefix):
            return prefix
    return parser_type or "UNKNOWN"


def _scan_cams_dbf_dates(path: Path) -> str:
    try:
        import dbfread
        table = dbfread.DBF(str(path), encoding="latin-1", load=True)
        fields = set(table.field_names)
        date_fields = []
        if "TRADDATE" in fields:
            date_fields.append("TRADDATE")
        if "REP_DATE" in fields:
            date_fields.append("REP_DATE")
        if "ASSET_DATE" in fields:
            date_fields.append("ASSET_DATE")
        best = ""
        for rec in table:
            for f in date_fields:
                iso = parse_date_str(str(rec.get(f) or ""))
                if iso and (not best or iso > best):
                    best = iso
            if best:
                break
        return best
    except Exception as exc:
        logger.debug("CAMS date scan %s: %s", path.name, exc)
        return ""


def _scan_kfintech_csv_dates(path: Path) -> str:
    try:
        with open(path, encoding="latin-1", newline="") as f:
            reader = csv.reader(f)
            header = next(reader, None)
            if not header:
                return ""
            cols = {c.strip().lower(): i for i, c in enumerate(header)}
            idx = cols.get("report date")
            if idx is None:
                for key, i in cols.items():
                    if "date" in key and "report" in key:
                        idx = i
                        break
            if idx is None:
                return ""
            best = ""
            for n, row in enumerate(reader):
                if n > 500:
                    break
                if idx < len(row):
                    iso = parse_date_str(row[idx])
                    if iso and (not best or iso > best):
                        best = iso
            return best
    except Exception as exc:
        logger.debug("KFintech date scan %s: %s", path.name, exc)
        return ""


def resolve_sort_date(
    *,
    to_date: str,
    from_date: str,
    dispatch_date_time: str,
    mail_received_at: str,
    path: Path,
    registrar: str,
) -> tuple[str, str]:
    if to_date:
        return to_date, "metadata_to_date"
    if from_date:
        return from_date, "metadata_from_date"
    if dispatch_date_time:
        iso = parse_date_str(dispatch_date_time[:10]) or parse_date_str(dispatch_date_time)
        if iso:
            return iso, "dispatch_date_time"
    if registrar == "CAMS":
        scanned = _scan_cams_dbf_dates(path)
        if scanned:
            return scanned, "file_scan"
        fn = _filename_date_cams(path.name)
        if fn:
            return fn, "filename"
    else:
        scanned = _scan_kfintech_csv_dates(path)
        if scanned:
            return scanned, "file_scan"
    if mail_received_at:
        iso = parse_date_str(mail_received_at[:10]) or parse_date_str(mail_received_at)
        if iso:
            return iso, "mail_received_at"
    return "", "none"


def _relative_extract_path(local_path: str) -> str:
    p = local_path.replace("\\", "/").strip()
    for prefix in ("CAMS/extracted/", "KFINTECH/extracted/"):
        if prefix in p:
            return p[p.index(prefix) :]
    if p.startswith("extracted/"):
        return p
    return p


def _absolute_from_relative(rel: str) -> Path | None:
    rel = rel.replace("\\", "/")
    full = DOWNLOADS_DIR / rel
    if full.is_file():
        return full
    return None


def _build_record(
    *,
    registrar: str,
    report_no: str,
    abs_path: Path,
    from_date: str = "",
    to_date: str = "",
    dispatch_date_time: str = "",
    mail_received_at: str = "",
) -> FileRecord | None:
    if not abs_path.is_file():
        return None
    rel = f"{registrar}/extracted/{abs_path.name}"
    parser_type = ""
    if registrar == "CAMS":
        parser_type = detect_cams_report_type(abs_path) or ""
        if report_no in ("", "UNKNOWN"):
            report_no = _report_no_from_cams_filename(abs_path.name, parser_type)
    else:
        parser_type = detect_kfintech_report_type(abs_path) or ""
        if report_no in ("", "UNKNOWN"):
            report_no = _report_no_from_kfintech(abs_path.name, parser_type)

    from_iso = parse_date_str(from_date)
    to_iso = parse_date_str(to_date)
    sort_date, date_source = resolve_sort_date(
        to_date=to_iso,
        from_date=from_iso,
        dispatch_date_time=dispatch_date_time,
        mail_received_at=mail_received_at,
        path=abs_path,
        registrar=registrar,
    )
    checksum, byte_size = file_checksum(abs_path)
    duration = compute_duration(from_iso, to_iso)

    broker_code = sniff_file_record_broker_code(
        abs_path, registrar, report_no=report_no, parser_type=parser_type
    )
    stage_reports = (
        KFINTECH_STAGE1_REPORTS if registrar == "KFINTECH" else CAMS_STAGE_REPORTS
    )
    is_bulk = report_no in stage_reports or report_no in PERIOD_BULK_REPORT_NOS

    return FileRecord(
        registrar=registrar,
        report_no=report_no,
        path=abs_path,
        relative_path=rel,
        filename=abs_path.name,
        from_date=from_iso,
        to_date=to_iso,
        duration_days=duration,
        sort_date=sort_date,
        date_source=date_source,
        checksum=checksum,
        byte_size=byte_size,
        is_period_bulk=is_bulk,
        parser_type=parser_type,
        broker_code=broker_code,
    )


def load_from_reports_db() -> list[FileRecord]:
    records: list[FileRecord] = []
    if not REPORTS_DB.is_file():
        logger.warning("reports.db not found at %s", REPORTS_DB)
        return records

    conn = sqlite3.connect(str(REPORTS_DB))
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute("""
            SELECT
                COALESCE(m.file_origin, '') AS registrar,
                COALESCE(rm.report_no, '') AS report_no,
                mf.local_path,
                mf.filename,
                COALESCE(rm.from_date, '') AS from_date,
                COALESCE(rm.to_date, '') AS to_date,
                COALESCE(rm.dispatch_date_time, '') AS dispatch_date_time,
                COALESCE(m.mail_received_at, '') AS mail_received_at
            FROM message_files mf
            JOIN messages m ON m.message_id = mf.message_id
            LEFT JOIN report_metadata rm ON rm.message_id = m.message_id
            WHERE mf.file_role = 'extracted'
              AND m.deleted = 0
              AND mf.local_path IS NOT NULL
              AND mf.local_path != ''
        """).fetchall()
    finally:
        conn.close()

    seen_paths: set[str] = set()
    for row in rows:
        registrar = (row["registrar"] or "").upper()
        if registrar not in ("CAMS", "KFINTECH"):
            if "CAMS" in (row["local_path"] or "").upper():
                registrar = "CAMS"
            elif "KFINTECH" in (row["local_path"] or "").upper():
                registrar = "KFINTECH"
            else:
                continue

        local_path = row["local_path"] or ""
        for part in re.split(r",\s*", local_path):
            part = part.strip()
            if not part:
                continue
            rel = _relative_extract_path(part)
            if rel in seen_paths:
                continue
            abs_path = _absolute_from_relative(rel)
            if not abs_path:
                continue
            seen_paths.add(rel)
            rec = _build_record(
                registrar=registrar,
                report_no=row["report_no"] or "",
                abs_path=abs_path,
                from_date=row["from_date"] or "",
                to_date=row["to_date"] or "",
                dispatch_date_time=row["dispatch_date_time"] or "",
                mail_received_at=row["mail_received_at"] or "",
            )
            if rec:
                records.append(rec)

    return records


def load_from_disk(existing_rel_paths: set[str]) -> list[FileRecord]:
    extra: list[FileRecord] = []
    for registrar, folder in (("CAMS", CAMS_DIR), ("KFINTECH", KFINTECH_DIR)):
        if not folder.is_dir():
            continue
        pattern = "*.dbf" if registrar == "CAMS" else "*.csv"
        for path in folder.glob(pattern):
            rel = f"{registrar}/extracted/{path.name}"
            if rel in existing_rel_paths:
                continue
            rec = _build_record(
                registrar=registrar,
                report_no="",
                abs_path=path,
            )
            if rec:
                extra.append(rec)
    return extra


def build_catalog(conn=None) -> list[FileRecord]:
    """Merge reports.db catalog with on-disk files not in metadata."""
    from_db = load_from_reports_db()
    rel_paths = {r.relative_path for r in from_db}
    from_disk = load_from_disk(rel_paths)
    merged = from_db + from_disk
    by_path: dict[str, FileRecord] = {}
    for rec in merged:
        by_path[rec.relative_path] = rec
    catalog = list(by_path.values())
    if conn is not None:
        from backend.etl.arn_sniff import enrich_catalog_broker_codes

        enrich_catalog_broker_codes(catalog, conn)
    with_arn = sum(1 for r in catalog if r.broker_code)
    logger.info(
        "Catalog: %d files (%d from reports.db, %d disk-only, %d with sniffed ARN)",
        len(catalog), len(from_db), len(from_disk), with_arn,
    )
    return catalog
