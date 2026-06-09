"""
cams_parser.py — Parse CAMS mailback DBF files into warehouse rows.

Report types:
  R2  — Transaction History
  R4  — Portfolio Summary (basic)
  R9  — Portfolio + Full Investor Detail
  R22 — AUM Summary (broker-level snapshot)
  R39 — Scheme Master
  R49 — SIP Register
"""

import logging
from datetime import date, datetime
from pathlib import Path
from typing import Any

try:
    import dbfread
except ImportError:
    raise ImportError("dbfread is required: pip install dbfread")

logger = logging.getLogger(__name__)

REGISTRAR = "CAMS"


# ─── Type normalizers ────────────────────────────────────────────────────────

def _safe_str(val: Any) -> str:
    if val is None:
        return ""
    return str(val).strip()


def _safe_float(val: Any) -> float | None:
    if val is None:
        return None
    try:
        return float(val)
    except (ValueError, TypeError):
        return None


def _date_str(val: Any) -> str:
    """Convert date/datetime/str to ISO string YYYY-MM-DD."""
    if val is None:
        return ""
    if isinstance(val, (date, datetime)):
        return val.strftime("%Y-%m-%d")
    return _safe_str(val)


def _normalize_trxn_type(raw: str) -> str:
    """Map CAMS raw TRXNTYPE codes to human-readable labels."""
    raw = raw.upper()
    if "SIP" in raw or "PSIP" in raw:
        return "SIP"
    if "REDEM" in raw or "RED" in raw:
        return "Redemption"
    if "SWITCH" in raw or "SWT" in raw:
        return "Switch"
    if "PURCHASE" in raw or "NEW" in raw or "ADD" in raw or "BUY" in raw:
        return "Purchase"
    if "DIVIDEND" in raw or "DIV" in raw:
        return "Dividend"
    if "REINV" in raw:
        return "Reinvestment"
    if "STP" in raw:
        return "STP"
    if "SWP" in raw:
        return "SWP"
    return raw.title()


# ─── R2: Transactions ────────────────────────────────────────────────────────

def parse_r2_transactions(dbf_path: Path) -> list[dict]:
    """Parse CAMS R2 (transaction history) DBF into warehouse transaction rows."""
    rows = []
    try:
        table = dbfread.DBF(str(dbf_path), encoding="latin-1", load=True)
        for rec in table:
            trxn_no = _safe_str(rec.get("TRXNNO") or rec.get("SEQ_NO") or "")
            if not trxn_no:
                continue
            rows.append({
                "registrar":     REGISTRAR,
                "folio_no":      _safe_str(rec.get("FOLIO_NO")),
                "pan":           _safe_str(rec.get("PAN")),
                "investor_name": _safe_str(rec.get("INV_NAME")),
                "scheme_code":   _safe_str(rec.get("PRODCODE")),
                "scheme_name":   _safe_str(rec.get("SCHEME")),
                "amc_code":      _safe_str(rec.get("AMC_CODE")),
                "broker_code":   _safe_str(rec.get("BROKCODE")),
                "trxn_type":     _normalize_trxn_type(_safe_str(rec.get("TRXNTYPE", ""))),
                "trxn_type_raw": _safe_str(rec.get("TRXN_TYPE_") or rec.get("TRXNTYPE")),
                "trade_date":    _date_str(rec.get("TRADDATE")),
                "post_date":     _date_str(rec.get("POSTDATE")),
                "units":         _safe_float(rec.get("UNITS")),
                "nav":           _safe_float(rec.get("PURPRICE")),
                "amount":        _safe_float(rec.get("AMOUNT")),
                "trxn_no":       f"CAMS-{trxn_no}",
                "remarks":       _safe_str(rec.get("TRXN_NATUR") or rec.get("REMARKS")),
                "stamp_duty":    _safe_float(rec.get("STAMP_DUTY")) or 0.0,
                "location":      _safe_str(rec.get("LOCATION")),
            })
    except Exception as exc:
        logger.error("Failed to parse R2 %s: %s", dbf_path, exc)
    logger.info("R2 %s: %d transactions", dbf_path.name, len(rows))
    return rows


# ─── R4 / R9: Portfolio ─────────────────────────────────────────────────────

def parse_portfolio(dbf_path: Path, report_date_override: str = "") -> list[dict]:
    """Parse CAMS R4 or R9 DBF into portfolio + client rows.

    Returns dict with keys 'portfolios' and 'clients'.
    """
    portfolios, clients = [], []
    try:
        table = dbfread.DBF(str(dbf_path), encoding="latin-1", load=True)
        for rec in table:
            folio   = _safe_str(rec.get("FOLIOCHK"))
            scheme  = _safe_str(rec.get("PRODUCT"))
            pan     = _safe_str(rec.get("PAN_NO"))
            guardian_pan = _safe_str(rec.get("GUARD_PAN"))
            rep_dt  = _date_str(rec.get("REP_DATE")) or report_date_override
            units   = _safe_float(rec.get("CLOS_BAL"))
            value   = _safe_float(rec.get("RUPEE_BAL"))
            nav     = (value / units) if (units and units > 0 and value) else None

            portfolios.append({
                "registrar":     REGISTRAR,
                "folio_no":      folio,
                "pan":           pan,
                "guardian_pan":  guardian_pan,
                "investor_name": _safe_str(rec.get("INV_NAME")),
                "scheme_code":   scheme,
                "scheme_name":   _safe_str(rec.get("SCH_NAME")),
                "amc_code":      _safe_str(rec.get("AMC_CODE")),
                "broker_code":   _safe_str(rec.get("BROKER_COD") or rec.get("BROKCODE")),
                "closing_units": units,
                "current_value": value,
                "nav":           nav,
                "report_date":   rep_dt,
                "city":          _safe_str(rec.get("CITY")),
                "tax_status":    _safe_str(rec.get("TAX_STATUS")),
                "holding_nature":_safe_str(rec.get("HOLDING_NA")),
            })

            # Extract client info from R9 (has more fields)
            if pan or guardian_pan or folio:
                clients.append({
                    "registrar":     REGISTRAR,
                    "pan":           pan,
                    "guardian_pan":  guardian_pan,
                    "folio_no":      folio,
                    "investor_name": _safe_str(rec.get("INV_NAME")),
                    "email":         _safe_str(rec.get("EMAIL")),
                    "mobile":        _safe_str(rec.get("MOBILE_NO") or rec.get("PHONE_RES")),
                    "address1":      _safe_str(rec.get("ADDRESS1")),
                    "address2":      _safe_str(rec.get("ADDRESS2")),
                    "address3":      _safe_str(rec.get("ADDRESS3")),
                    "city":          _safe_str(rec.get("CITY")),
                    "state":         "",
                    "pincode":       _safe_str(rec.get("PINCODE")),
                    "date_of_birth": _date_str(rec.get("INV_DOB")),
                    "tax_status":    _safe_str(rec.get("TAX_STATUS")),
                    "occupation":    _safe_str(rec.get("OCCUPATION")),
                    "bank_name":     _safe_str(rec.get("BANK_NAME")),
                    "bank_account":  _safe_str(rec.get("AC_NO")),
                    "bank_ifsc":     _safe_str(rec.get("IFSC_CODE")),
                    "nominee_name":  _safe_str(rec.get("NOM_NAME")),
                    "kyc_status":    "Y",
                })
    except Exception as exc:
        logger.error("Failed to parse portfolio %s: %s", dbf_path, exc)

    logger.info("Portfolio %s: %d holdings, %d clients", dbf_path.name, len(portfolios), len(clients))
    return {"portfolios": portfolios, "clients": clients}


# ─── R22: AUM Snapshots ──────────────────────────────────────────────────────

def parse_r22_aum(dbf_path: Path) -> list[dict]:
    """Parse CAMS R22 (AUM Summary) DBF into aum_snapshots rows."""
    rows = []
    try:
        table = dbfread.DBF(str(dbf_path), encoding="latin-1", load=True)
        for rec in table:
            # ASSET_DATE is a string like '30-May-2026'
            asset_date_raw = _safe_str(rec.get("ASSET_DATE", ""))
            try:
                asset_date = datetime.strptime(asset_date_raw, "%d-%b-%Y").strftime("%Y-%m-%d")
            except ValueError:
                asset_date = asset_date_raw

            rows.append({
                "registrar":     REGISTRAR,
                "snapshot_date": asset_date,
                "broker_code":   _safe_str(rec.get("BROK_DLR_C")),
                "folio_no":      _safe_str(rec.get("FOLIO")),
                "investor_name": _safe_str(rec.get("INV_NAME")),
                "pan":           "",
                "scheme_code":   _safe_str(rec.get("PRODUCT")),
                "scheme_name":   _safe_str(rec.get("SCHEME_NAM")),
                "amc_code":      "",
                "units":         _safe_float(rec.get("UNITS")),
                "nav":           _safe_float(rec.get("NAV")),
                "value":         _safe_float(rec.get("CLOSING_AS")),
                "city":          _safe_str(rec.get("CITY")),
            })
    except Exception as exc:
        logger.error("Failed to parse R22 %s: %s", dbf_path, exc)
    logger.info("R22 %s: %d snapshots", dbf_path.name, len(rows))
    return rows


# ─── R39: Scheme Master ──────────────────────────────────────────────────────

def parse_r39_scheme_master(dbf_path: Path) -> list[dict]:
    """Parse CAMS R39 (Scheme Master) DBF into scheme_master rows."""
    rows = []
    try:
        table = dbfread.DBF(str(dbf_path), encoding="latin-1", load=True)
        for rec in table:
            code = _safe_str(rec.get("SCH_CODE"))
            if not code:
                continue
            rows.append({
                "registrar":   REGISTRAR,
                "amc_code":    _safe_str(rec.get("AMC_CODE")),
                "amc_name":    _safe_str(rec.get("AMC")),
                "scheme_code": code,
                "scheme_name": _safe_str(rec.get("SCH_NAME")),
                "scheme_type": _safe_str(rec.get("SCH_TYPE")),
                "isin":        _safe_str(rec.get("ISIN", "")),
            })
    except Exception as exc:
        logger.error("Failed to parse R39 %s: %s", dbf_path, exc)
    logger.info("R39 %s: %d schemes", dbf_path.name, len(rows))
    return rows


# ─── R49: SIP Register ───────────────────────────────────────────────────────

_SIP_TYPE_MAP = {
    "SI": "SIP", "STP": "STP", "SWP": "SWP", "SO": "SWP",
    "SD": "SIP", "SID": "SIP",
}


def parse_r49_sip(dbf_path: Path) -> list[dict]:
    """Parse CAMS R49 (SIP Register) DBF into sip_register rows."""
    rows = []
    try:
        table = dbfread.DBF(str(dbf_path), encoding="latin-1", load=True)
        for rec in table:
            raw_type = _safe_str(rec.get("AUT_TRNTYP", "")).upper()
            sip_type = _SIP_TYPE_MAP.get(raw_type, raw_type or "SIP")
            cease    = _date_str(rec.get("CEASE_DATE"))
            status   = "CEASED" if cease else "ACTIVE"

            rows.append({
                "registrar":     REGISTRAR,
                "folio_no":      _safe_str(rec.get("FOLIO_NO")),
                "pan":           _safe_str(rec.get("PAN")),
                "investor_name": _safe_str(rec.get("INV_NAME")),
                "scheme_code":   _safe_str(rec.get("SCHEME_COD") or rec.get("PRODUCT")),
                "scheme_name":   _safe_str(rec.get("SCHEME")),
                "sip_type":      sip_type,
                "sip_amount":    _safe_float(rec.get("AUTO_AMOUN")),
                "frequency":     _safe_str(rec.get("PERIODICIT")),
                "from_date":     _date_str(rec.get("FROM_DATE")),
                "to_date":       _date_str(rec.get("TO_DATE")),
                "cease_date":    cease,
                "reg_date":      _date_str(rec.get("REG_DATE")),
                "status":        status,
                "broker_code":   "",  # R49 has no broker field; backfilled after ETL
            })
    except Exception as exc:
        logger.error("Failed to parse R49 %s: %s", dbf_path, exc)
    logger.info("R49 %s: %d SIPs", dbf_path.name, len(rows))
    return rows


# ─── File type detector ──────────────────────────────────────────────────────

def detect_cams_report_type(dbf_path: Path) -> str | None:
    """Detect CAMS report type from DBF field names."""
    try:
        table = dbfread.DBF(str(dbf_path), encoding="latin-1")
        fields = set(table.field_names)
        if "BROK_DLR_C" in fields and "CLOSING_AS" in fields:
            return "R22"
        if "AMC_CODE" in fields and "AMC" in fields and "SCH_CODE" in fields:
            return "R39"
        if "AUT_TRNTYP" in fields and "AUTO_AMOUN" in fields:
            return "R49"
        if "FOLIOCHK" in fields and "CLOS_BAL" in fields:
            return "R9"  # R4 and R9 have same structure
        if "TRXNNO" in fields and "TRADDATE" in fields:
            return "R2"
    except Exception as exc:
        logger.warning("Could not detect type for %s: %s", dbf_path, exc)
    return None
