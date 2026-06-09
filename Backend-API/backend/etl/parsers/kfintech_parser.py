"""
kfintech_parser.py — Parse KFintech mailback CSV files into warehouse rows.

Report types:
  MFSD201 / UM*  — Transaction History
  MFSD203 / ST*  — Cumulative Portfolio / AUM
  MFSD211        — Client/Folio Master (ST* files are same format)
  MFSD243        — SIP Register
  MFSD307        — Capital Gains
  MFSD313        — SIP Registration data
"""

import csv
import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

REGISTRAR = "KFINTECH"

# Column count heuristics per report type
_MFSD201_MIN_COLS = 80   # Transaction file has 80+ columns
_MFSD203_MIN_COLS = 28   # Cumulative AUM has ~30 cols
_MFSD307_MIN_COLS = 15   # Capital gains


# ─── Helpers ─────────────────────────────────────────────────────────────────

def _safe_str(val: Any) -> str:
    if val is None:
        return ""
    return str(val).strip()


def _safe_float(val: Any) -> float | None:
    if val is None or _safe_str(val) == "":
        return None
    try:
        return float(str(val).replace(",", ""))
    except (ValueError, TypeError):
        return None


def _parse_date(val: str) -> str:
    """Parse various date formats to YYYY-MM-DD."""
    val = _safe_str(val)
    if not val:
        return ""
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%d-%b-%Y", "%Y-%m-%d", "%m/%d/%Y"):
        try:
            return datetime.strptime(val, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return val


def _normalize_trxn_type(raw: str) -> str:
    raw_up = raw.upper()
    if "SIP" in raw_up or "SYSTEMATIC INVESTMENT" in raw_up:
        return "SIP"
    if "REDEMPTION" in raw_up or "REDEEM" in raw_up:
        return "Redemption"
    if "SWITCH" in raw_up:
        return "Switch"
    if "PURCHASE" in raw_up or "NEW" in raw_up or "ADD" in raw_up:
        return "Purchase"
    if "DIVIDEND" in raw_up:
        return "Dividend"
    if "STP" in raw_up:
        return "STP"
    if "SWP" in raw_up:
        return "SWP"
    return raw.title()


def _read_csv(path: Path) -> list[dict]:
    """Read a CSV file, return list of row dicts."""
    try:
        with open(path, encoding="latin-1", newline="") as f:
            reader = csv.DictReader(f)
            return [row for row in reader]
    except Exception as exc:
        logger.error("Failed to read CSV %s: %s", path, exc)
        return []


# ─── MFSD201: Transactions ─────────────────────────────────────────────────────

_MFSD201_HEADER_MARKERS = frozenset(
    {"product code", "transaction number", "folio number"}
)


def _dict_get(row: dict[str, str], *keys: str) -> str:
    """Return first matching column value (case-insensitive header match)."""
    if not row:
        return ""
    norm = {k.strip().lower(): v for k, v in row.items()}
    for key in keys:
        val = norm.get(key.strip().lower())
        if val is not None and _safe_str(val):
            return _safe_str(val)
    return ""


def _mfsd201_row_from_dict(row: dict[str, str], *, line_no: int, csv_path: Path) -> dict | None:
    trxn_no = _dict_get(row, "Transaction Number")
    if not trxn_no:
        trxn_no = f"KF-{csv_path.stem}-{line_no}"

    trxn_desc = _dict_get(row, "Transaction Description", "Transaction Type")
    remarks = _dict_get(row, "Remarks")
    txn_id = _dict_get(row, "Transaction ID")
    if txn_id and txn_id not in remarks:
        remarks = f"{remarks} | {txn_id}".strip(" |")

    return {
        "registrar":     REGISTRAR,
        "folio_no":      _dict_get(row, "Folio Number"),
        "pan":           _dict_get(row, "PAN1", "PAN"),
        "investor_name": _dict_get(row, "Investor Name"),
        "scheme_code":   _dict_get(row, "Scheme Code"),
        "scheme_name":   _dict_get(row, "Fund Description"),
        "amc_code":      _dict_get(row, "Fund", "Product Code"),
        "broker_code":   _dict_get(row, "Agent Code"),
        "trxn_type":     _normalize_trxn_type(trxn_desc),
        "trxn_type_raw": trxn_desc,
        "trade_date":    _parse_date(_dict_get(row, "Transaction Date")),
        "post_date":     _parse_date(_dict_get(row, "Process Date")),
        "units":         _safe_float(_dict_get(row, "Units")),
        "nav":           _safe_float(_dict_get(row, "Price", "Nav")),
        "amount":        _safe_float(_dict_get(row, "Amount")),
        "trxn_no":       f"KFINTECH-{trxn_no}",
        "remarks":       remarks,
        "stamp_duty":    _safe_float(_dict_get(row, "Stamp Duty Charges")) or 0.0,
        "location":      _dict_get(row, "Branch Name", "InvestorState", "City"),
    }


def _mfsd201_row_from_parts(parts: list[str], *, line_no: int, csv_path: Path) -> dict | None:
    """Positional fallback for headerless MFSD201 (current mailback layout)."""
    if len(parts) < 20:
        return None

    trxn_no = _safe_str(parts[6])
    if not trxn_no:
        trxn_no = f"KF-{csv_path.stem}-{line_no}"

    trxn_desc = _safe_str(parts[29] if len(parts) > 29 else "")
    if not trxn_desc and len(parts) > 30:
        trxn_desc = _safe_str(parts[30])

    return {
        "registrar":     REGISTRAR,
        "folio_no":      _safe_str(parts[2]),
        "pan":           _safe_str(parts[47] if len(parts) > 47 else ""),
        "investor_name": _safe_str(parts[9] if len(parts) > 9 else ""),
        "scheme_code":   _safe_str(parts[3]),
        "scheme_name":   _safe_str(parts[4]),
        "amc_code":      _safe_str(parts[1]),
        "broker_code":   _safe_str(parts[19] if len(parts) > 19 else ""),
        "trxn_type":     _normalize_trxn_type(trxn_desc),
        "trxn_type_raw": trxn_desc,
        "trade_date":    _parse_date(parts[14] if len(parts) > 14 else ""),
        "post_date":     _parse_date(parts[15] if len(parts) > 15 else ""),
        "units":         _safe_float(parts[17] if len(parts) > 17 else ""),
        "nav":           _safe_float(parts[16] if len(parts) > 16 else ""),
        "amount":        _safe_float(parts[18] if len(parts) > 18 else ""),
        "trxn_no":       f"KFINTECH-{trxn_no}",
        "remarks":       _safe_str(parts[48] if len(parts) > 48 else ""),
        "stamp_duty":    _safe_float(parts[85] if len(parts) > 85 else "") or 0.0,
        "location":      _safe_str(parts[12] if len(parts) > 12 else ""),
    }


def _mfsd201_has_header(first_row: list[str]) -> bool:
    markers = {c.strip().lower() for c in first_row}
    return bool(markers & _MFSD201_HEADER_MARKERS)


def parse_mfsd201_transactions(csv_path: Path) -> list[dict]:
    """Parse KFintech MFSD201 transaction CSV (header row or legacy positional)."""
    rows: list[dict] = []
    try:
        with open(csv_path, encoding="latin-1", newline="") as f:
            reader = csv.reader(f)
            first = next(reader, None)
            if not first:
                return rows

            if _mfsd201_has_header(first):
                headers = [h.strip() for h in first]
                for line_no, parts in enumerate(reader, start=1):
                    if len(parts) < 10:
                        continue
                    row_dict = {
                        headers[i]: parts[i] if i < len(parts) else ""
                        for i in range(len(headers))
                    }
                    try:
                        parsed = _mfsd201_row_from_dict(
                            row_dict, line_no=line_no, csv_path=csv_path
                        )
                        if parsed and parsed["folio_no"]:
                            rows.append(parsed)
                    except Exception as exc:
                        logger.debug("Skip line %d in %s: %s", line_no, csv_path.name, exc)
            else:
                for line_no, parts in enumerate([first, *reader]):
                    if len(parts) < 20:
                        continue
                    if parts[0].lower() in ("product code", "product_code", "amc"):
                        continue
                    try:
                        parsed = _mfsd201_row_from_parts(
                            parts, line_no=line_no, csv_path=csv_path
                        )
                        if parsed and parsed["folio_no"]:
                            rows.append(parsed)
                    except Exception as exc:
                        logger.debug("Skip line %d in %s: %s", line_no, csv_path.name, exc)

    except Exception as exc:
        logger.error("Failed to parse MFSD201 %s: %s", csv_path, exc)

    logger.info("MFSD201 %s: %d transactions", csv_path.name, len(rows))
    return rows


# ─── MFSD203 / ST*: Portfolio AUM ────────────────────────────────────────────

def parse_mfsd203_portfolio(csv_path: Path) -> dict:
    """
    Parse KFintech MFSD203 (cumulative AUM) CSV.

    Header columns (actual):
      0=Product Code, 1=Fund, 2=Folio Number, 3=Scheme Code, 4=Fund Description,
      5=Balance(units), 6=Pledged, 7=Transaction Date, 8=Transaction Type,
      9=Hold Mode, 10=Agent Code (broker_code), 11=Broker Code, 14=Investor Name,
      15=Address#1, 16=Address#2, 17=Address#3, 18=City, 19=Pincode,
      23=Email, 24=AUM, 25=NAV, 26=Report Date, 30=PAN, 36=Mobile No

    Returns dict with 'portfolios', 'aum_snapshots', 'clients'.
    """
    portfolios, aum_snapshots, clients = [], [], []
    seen_pans: set[str] = set()

    try:
        with open(csv_path, encoding="latin-1", newline="") as f:
            reader = csv.reader(f)
            next(reader, None)   # skip header row
            for row in reader:
                if len(row) < 27:
                    continue
                try:
                    amc_code    = _safe_str(row[1])
                    folio_no    = _safe_str(row[2])
                    scheme_code = _safe_str(row[3])
                    scheme_name = _safe_str(row[4])
                    units       = _safe_float(row[5])
                    broker_code = _safe_str(row[10])  # Agent Code (ARN)
                    inv_name    = _safe_str(row[14])
                    address1    = _safe_str(row[15])
                    address2    = _safe_str(row[16])
                    address3    = _safe_str(row[17])
                    city        = _safe_str(row[18])
                    pincode     = _safe_str(row[19])
                    email       = _safe_str(row[23])
                    value       = _safe_float(row[24])    # AUM
                    nav         = _safe_float(row[25])    # NAV
                    report_date = _parse_date(_safe_str(row[26]))
                    pan         = _safe_str(row[30]) if len(row) > 30 else ""
                    mobile      = _safe_str(row[36]) if len(row) > 36 else ""

                    full_scheme_code = f"{amc_code}{scheme_code}"

                    portfolios.append({
                        "registrar":      REGISTRAR,
                        "folio_no":       folio_no,
                        "pan":            pan,
                        "investor_name":  inv_name,
                        "scheme_code":    full_scheme_code,
                        "scheme_name":    scheme_name,
                        "amc_code":       amc_code,
                        "broker_code":    broker_code,
                        "closing_units":  units,
                        "current_value":  value,
                        "nav":            nav,
                        "report_date":    report_date,
                        "city":           city,
                        "tax_status":     "",
                        "holding_nature": "",
                    })

                    aum_snapshots.append({
                        "registrar":     REGISTRAR,
                        "snapshot_date": report_date,
                        "broker_code":   broker_code,
                        "folio_no":      folio_no,
                        "investor_name": inv_name,
                        "pan":           pan,
                        "scheme_code":   full_scheme_code,
                        "scheme_name":   scheme_name,
                        "amc_code":      amc_code,
                        "units":         units,
                        "nav":           nav,
                        "value":         value,
                        "city":          city,
                    })

                    if pan and pan not in seen_pans:
                        seen_pans.add(pan)
                        clients.append({
                            "registrar":     REGISTRAR,
                            "pan":           pan,
                            "investor_name": inv_name,
                            "email":         email,
                            "mobile":        mobile,
                            "address1":      address1,
                            "address2":      address2,
                            "address3":      address3,
                            "city":          city,
                            "state":         "",
                            "pincode":       pincode,
                            "date_of_birth": "",
                            "tax_status":    "",
                            "occupation":    "",
                            "bank_name":     "",
                            "bank_account":  "",
                            "bank_ifsc":     "",
                            "nominee_name":  "",
                            "kyc_status":    "Y",
                        })
                except (IndexError, Exception) as exc:
                    logger.debug("Skip MFSD203 row in %s: %s", csv_path.name, exc)

    except Exception as exc:
        logger.error("Failed to parse MFSD203 %s: %s", csv_path, exc)

    logger.info("MFSD203 %s: %d portfolios (total value=%s)",
                csv_path.name, len(portfolios),
                round(sum(p["current_value"] or 0 for p in portfolios), 0))
    return {"portfolios": portfolios, "aum_snapshots": aum_snapshots, "clients": clients}



# ─── MFSD211 / ST*: Client/Folio Master ─────────────────────────────────────

def parse_mfsd211_client_master(csv_path: Path) -> dict:
    """Parse KFintech MFSD211 or ST* client/folio master CSV.

    Returns dict with 'portfolios' and 'clients'.
    """
    portfolios, clients = [], []
    seen_pans = set()

    try:
        rows = _read_csv(csv_path)
        for row in rows:
            vals = list(row.values())
            if len(vals) < 40:
                continue
            try:
                # MFSD211 / ST* positional layout
                prod_code  = _safe_str(vals[0])
                amc_code   = _safe_str(vals[1])
                folio_no   = _safe_str(vals[2])
                scheme_name= _safe_str(vals[3])
                inv_name   = _safe_str(vals[4])
                address1   = _safe_str(vals[7])
                address2   = _safe_str(vals[8])
                address3   = _safe_str(vals[9])
                city       = _safe_str(vals[10])
                pincode    = _safe_str(vals[11])
                state      = _safe_str(vals[12])
                dob        = _parse_date(_safe_str(vals[15]))
                email      = _safe_str(vals[28])
                pan        = _safe_str(row.get("PAN Number") or (vals[44] if len(vals) > 44 else ""))
                guardian_pan = _safe_str(row.get("GuardPanNo") or (vals[65] if len(vals) > 65 else ""))
                mobile     = _safe_str(row.get("Mobile Number") or (vals[45] if len(vals) > 45 else ""))
                tax_status = _safe_str(row.get("Tax Status") or (vals[26] if len(vals) > 26 else ""))
                broker_code= _safe_str(row.get("Broker Code") or (vals[41] if len(vals) > 41 else ""))
                bank_acc   = _safe_str(vals[29])
                bank_name  = _safe_str(vals[30])
                ifsc       = _safe_str(vals[57])
                kyc        = "Y"

                portfolios.append({
                    "registrar":     REGISTRAR,
                    "folio_no":      folio_no,
                    "pan":           pan,
                    "guardian_pan":  guardian_pan,
                    "investor_name": inv_name,
                    "scheme_code":   f"{amc_code}{prod_code}",
                    "scheme_name":   scheme_name,
                    "amc_code":      amc_code,
                    "broker_code":   broker_code,
                    "closing_units": None,
                    "current_value": None,
                    "nav":           None,
                    "report_date":   "",
                    "city":          city,
                    "tax_status":    tax_status,
                    "holding_nature":"",
                })

                uid_key = f"{pan}|{guardian_pan}|{folio_no}"
                if uid_key not in seen_pans and (pan or guardian_pan or folio_no):
                    seen_pans.add(uid_key)
                    clients.append({
                        "registrar":     REGISTRAR,
                        "pan":           pan,
                        "guardian_pan":  guardian_pan,
                        "folio_no":      folio_no,
                        "investor_name": inv_name,
                        "email":         email,
                        "mobile":        mobile,
                        "address1":      address1,
                        "address2":      address2,
                        "address3":      address3,
                        "city":          city,
                        "state":         state,
                        "pincode":       pincode,
                        "date_of_birth": dob,
                        "tax_status":    tax_status,
                        "occupation":    "",
                        "bank_name":     bank_name,
                        "bank_account":  bank_acc,
                        "bank_ifsc":     ifsc,
                        "nominee_name":  _safe_str(vals[52]) if len(vals) > 52 else "",
                        "kyc_status":    kyc,
                    })
            except (IndexError, Exception) as exc:
                logger.debug("Skip row in %s: %s", csv_path.name, exc)

    except Exception as exc:
        logger.error("Failed to parse MFSD211 %s: %s", csv_path, exc)

    logger.info("MFSD211 %s: %d folios, %d clients", csv_path.name, len(portfolios), len(clients))
    return {"portfolios": portfolios, "clients": clients}


# ─── MFSD243 / MFSD313: SIP Register ────────────────────────────────────────

def parse_mfsd243_sip(csv_path: Path) -> list[dict]:
    """Parse KFintech MFSD243/MFSD313 SIP register CSV.

    MFSD243 columns: 0=Zone, 1=Branch, 2=Location, 3=Ihno, 4=Folio,
    5=Investor Name, 6=RegistrationDate, 7=Start Date, 8=End Date,
    9=No Of Installments, 10=Amount, 11=Scheme, 12=Plan, 13=AgentCode,
    16=Scheme Name, 17=PAN, 22=Frequency, 23=Trtype, 26=TerminateDate,
    27=Status
    """
    rows = []
    try:
        raw_rows = _read_csv(csv_path)
        for row in raw_rows:
            vals = list(row.values())
            if len(vals) < 17:
                continue
            try:
                cease  = _parse_date(_safe_str(vals[26]) if len(vals) > 26 else "")
                status_raw = _safe_str(vals[27]) if len(vals) > 27 else ""
                status = "CEASED" if cease or status_raw.upper() in ("TERMINATED", "CEASED") else "ACTIVE"
                rows.append({
                    "registrar":     REGISTRAR,
                    "folio_no":      _safe_str(vals[4]) if len(vals) > 4 else "",
                    "pan":           _safe_str(vals[17]) if len(vals) > 17 else "",
                    "investor_name": _safe_str(vals[5]) if len(vals) > 5 else "",
                    "scheme_code":   _safe_str(vals[21]) if len(vals) > 21 else "",
                    "scheme_name":   _safe_str(vals[16]) if len(vals) > 16 else "",
                    "sip_type":      _safe_str(vals[23]) if len(vals) > 23 else "SIP",
                    "sip_amount":    _safe_float(vals[10]) if len(vals) > 10 else None,
                    "frequency":     _safe_str(vals[22]) if len(vals) > 22 else "",
                    "from_date":     _parse_date(_safe_str(vals[7]) if len(vals) > 7 else ""),
                    "to_date":       _parse_date(_safe_str(vals[8]) if len(vals) > 8 else ""),
                    "cease_date":    cease,
                    "reg_date":      _parse_date(_safe_str(vals[6]) if len(vals) > 6 else ""),
                    "status":        status,
                    "broker_code":   _safe_str(vals[13]) if len(vals) > 13 else "",
                })
            except (IndexError, Exception) as exc:
                logger.debug("Skip SIP row in %s: %s", csv_path.name, exc)
    except Exception as exc:
        logger.error("Failed to parse SIP %s: %s", csv_path, exc)

    logger.info("SIP %s: %d rows", csv_path.name, len(rows))
    return rows



# ─── MFSD307: Capital Gains ──────────────────────────────────────────────────

def parse_mfsd307_capital_gains(csv_path: Path) -> list[dict]:
    """Parse KFintech MFSD307 capital gains CSV."""
    rows = []
    try:
        raw_rows = _read_csv(csv_path)
        for row in raw_rows:
            vals = list(row.values())
            if len(vals) < 10:
                continue
            try:
                # Positional: scheme_code, amc_code, folio, scheme_name, inv_name,
                #   trade_date, units, purchase_nav, sale_nav, gain_loss, holding_days ...
                units       = _safe_float(vals[6] if len(vals) > 6 else "")
                pur_nav     = _safe_float(vals[7] if len(vals) > 7 else "")
                sale_nav    = _safe_float(vals[8] if len(vals) > 8 else "")
                gain_loss   = _safe_float(vals[9] if len(vals) > 9 else "")
                holding_days= int(_safe_float(vals[10]) or 0) if len(vals) > 10 else 0
                pur_amt     = (units or 0) * (pur_nav or 0)
                sale_amt    = (units or 0) * (sale_nav or 0)
                # LTCG if holding > 365 for equity (> 1095 for debt), use 365 as default
                gain_type   = "LTCG" if holding_days >= 365 else "STCG"

                broker_code = _safe_str(vals[19] if len(vals) > 19 else "")
                rows.append({
                    "registrar":       REGISTRAR,
                    "folio_no":        _safe_str(vals[2] if len(vals) > 2 else ""),
                    "pan":             _safe_str(vals[47] if len(vals) > 47 else ""),
                    "investor_name":   _safe_str(vals[9] if len(vals) > 9 else ""),
                    "scheme_code":     _safe_str(vals[3] if len(vals) > 3 else ""),
                    "scheme_name":     _safe_str(vals[4] if len(vals) > 4 else ""),
                    "amc_code":        _safe_str(vals[1] if len(vals) > 1 else ""),
                    "broker_code":     broker_code,
                    "trade_date":      _parse_date(_safe_str(vals[14] if len(vals) > 14 else "")),
                    "units":           units,
                    "purchase_nav":    pur_nav,
                    "sale_nav":        sale_nav,
                    "purchase_amount": pur_amt,
                    "sale_amount":     sale_amt,
                    "gain_loss":       gain_loss,
                    "gain_type":       gain_type,
                    "holding_days":    holding_days,
                })
            except (IndexError, Exception) as exc:
                logger.debug("Skip gain row in %s: %s", csv_path.name, exc)

    except Exception as exc:
        logger.error("Failed to parse MFSD307 %s: %s", csv_path, exc)

    logger.info("MFSD307 %s: %d capital gain rows", csv_path.name, len(rows))
    return rows


# ─── File type detector ──────────────────────────────────────────────────────

def _sniff_kfintech_header(csv_path: Path) -> list[str]:
    try:
        with open(csv_path, encoding="latin-1", newline="") as f:
            return next(csv.reader(f), [])
    except OSError:
        return []


def detect_kfintech_report_type(csv_path: Path) -> str | None:
    """Detect KFintech report type from filename, then CSV header."""
    name = csv_path.stem.upper()

    # Filename wins for known MFSD report codes (307 shares MFSD201-like headers).
    for prefix, rtype in (
        ("MFSD201", "MFSD201"),
        ("MFSD203", "MFSD203"),
        ("MFSD211", "MFSD211"),
        ("MFSD243", "MFSD243"),
        ("MFSD307", "MFSD307"),
        ("MFSD310", "MFSD310"),
        ("MFSD311", "MFSD311"),
        ("MFSD313", "MFSD313"),
    ):
        if name.startswith(prefix):
            return rtype

    if re.match(r"^\d+ST\d+", name):
        return "MFSD211"
    if re.match(r"^\d+UM\d+", name):
        return "MFSD203"

    header = _sniff_kfintech_header(csv_path)
    hset = {c.strip().lower() for c in header}
    if "transaction number" in hset:
        return "MFSD201"
    if "balance" in hset and "aum" in hset:
        return "MFSD203"
    return None
