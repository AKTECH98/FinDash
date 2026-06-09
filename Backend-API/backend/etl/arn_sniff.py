"""
arn_sniff.py — Peek broker ARN (broker_code) from extract files for catalog grouping.
"""

from __future__ import annotations

import csv
import logging
import re
from pathlib import Path

from backend.broker_code import normalize_broker_code
from backend.etl.parsers.cams_parser import detect_cams_report_type
from backend.etl.parsers.kfintech_parser import detect_kfintech_report_type

logger = logging.getLogger(__name__)


def sniff_kfintech_broker_code(path: Path) -> str:
    """Read Agent Code from the first data row of a KFintech CSV."""
    try:
        with open(path, encoding="latin-1", newline="") as f:
            reader = csv.reader(f)
            header = next(reader, None)
            if not header:
                return ""
            cols = {c.strip().lower(): i for i, c in enumerate(header)}
            for key in ("agent code", "broker code"):
                idx = cols.get(key)
                if idx is None:
                    for k, i in cols.items():
                        if key.replace(" ", "") in k.replace(" ", ""):
                            idx = i
                            break
                if idx is not None:
                    for row in reader:
                        if idx < len(row):
                            code = normalize_broker_code(row[idx])
                            if code:
                                return code
                        break
                    break
            for row in reader:
                break
    except OSError as exc:
        logger.debug("KFintech ARN sniff %s: %s", path.name, exc)
    return ""


def sniff_cams_broker_code(path: Path) -> str:
    """Read broker ARN from the first DBF record."""
    try:
        import dbfread

        rtype = detect_cams_report_type(path) or ""
        table = dbfread.DBF(str(path), encoding="latin-1", load=True)
        for rec in table:
            if rtype == "R22":
                return normalize_broker_code(str(rec.get("BROK_DLR_C") or ""))
            if rtype in ("R4", "R9"):
                return normalize_broker_code(
                    str(rec.get("BROKER_COD") or rec.get("BROKCODE") or "")
                )
            if rtype == "R2":
                return normalize_broker_code(str(rec.get("BROKCODE") or ""))
            if rtype == "R49":
                return ""
            fields = set(table.field_names)
            if "BROK_DLR_C" in fields:
                return normalize_broker_code(str(rec.get("BROK_DLR_C") or ""))
            if "BROKER_COD" in fields:
                return normalize_broker_code(str(rec.get("BROKER_COD") or ""))
            if "BROKCODE" in fields:
                return normalize_broker_code(str(rec.get("BROKCODE") or ""))
            break
    except Exception as exc:
        logger.debug("CAMS ARN sniff %s: %s", path.name, exc)
    return ""


def sniff_broker_code(path: Path, registrar: str) -> str:
    reg = (registrar or "").upper()
    if reg == "KFINTECH":
        return sniff_kfintech_broker_code(path)
    if reg == "CAMS":
        return sniff_cams_broker_code(path)
    return ""


def sniff_kfintech_sip_broker_code(path: Path) -> str:
    """Read AgentCode from MFSD243/MFSD313 SIP CSV (column or index 13)."""
    try:
        with open(path, encoding="latin-1", newline="") as f:
            reader = csv.reader(f)
            header = next(reader, None)
            if header:
                cols = {c.strip().lower(): i for i, c in enumerate(header)}
                idx = cols.get("agentcode")
                if idx is None:
                    for key, i in cols.items():
                        if "agent" in key and "code" in key:
                            idx = i
                            break
                for row in reader:
                    if idx is not None and idx < len(row):
                        code = normalize_broker_code(row[idx])
                        if code:
                            return code
                    elif len(row) > 13:
                        code = normalize_broker_code(row[13])
                        if code:
                            return code
                    break
    except OSError as exc:
        logger.debug("SIP ARN sniff %s: %s", path.name, exc)
    return ""


def sniff_cams_folio(path: Path) -> str:
    """First folio number from a CAMS DBF (for R49 warehouse lookup)."""
    try:
        import dbfread

        table = dbfread.DBF(str(path), encoding="latin-1", load=True)
        for rec in table:
            return str(rec.get("FOLIO_NO") or rec.get("FOLIOCHK") or "").strip()
    except Exception:
        pass
    return ""


def _catalog_report_no(rec: FileRecord) -> str:
    rn = (rec.report_no or "").strip()
    if rn == "WBR4":
        return "WBR9"
    return rn or rec.parser_type or ""


def enrich_catalog_broker_codes(
    records: list[FileRecord],
    conn=None,
) -> None:
    """Fill missing ARNs on SIP files via sniff, warehouse folio, or single-ARN heuristic."""
    for registrar in ("CAMS", "KFINTECH"):
        known_in_catalog = {
            r.broker_code
            for r in records
            if r.registrar == registrar and r.broker_code
        }
        for rec in records:
            if rec.registrar != registrar or rec.broker_code:
                continue
            pr = _catalog_report_no(rec)
            if registrar == "KFINTECH" and pr in ("MFSD313", "MFSD243"):
                rec.broker_code = sniff_kfintech_sip_broker_code(rec.path)
            if registrar == "CAMS" and pr == "WBR49":
                if conn is not None:
                    folio = sniff_cams_folio(rec.path)
                    if folio:
                        row = conn.execute(
                            """
                            SELECT broker_code FROM portfolios
                            WHERE registrar = ? AND folio_no = ?
                              AND broker_code IS NOT NULL AND TRIM(broker_code) != ''
                            LIMIT 1
                            """,
                            (registrar, folio),
                        ).fetchone()
                        if row:
                            rec.broker_code = normalize_broker_code(row[0])
            if not rec.broker_code and len(known_in_catalog) == 1:
                rec.broker_code = next(iter(known_in_catalog))


def sniff_file_record_broker_code(
    path: Path,
    registrar: str,
    report_no: str = "",
    parser_type: str = "",
) -> str:
    """Sniff ARN; for KFintech ST*/UM* without Agent Code in row, leave empty."""
    code = sniff_broker_code(path, registrar)
    if code:
        return code
    rtype = parser_type or ""
    if registrar.upper() == "KFINTECH":
        rtype = rtype or detect_kfintech_report_type(path) or ""
        if rtype in ("MFSD243", "MFSD313") or (report_no or "") in ("MFSD243", "MFSD313"):
            return sniff_kfintech_sip_broker_code(path)
        if rtype in ("MFSD211",) or re.match(r"^\d+ST\d+", path.stem.upper()):
            logger.debug("No Agent Code in %s (folio master); ARN may backfill", path.name)
    return ""
