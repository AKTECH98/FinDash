"""Paths, registrars, and report catalog constants."""

from __future__ import annotations

from pathlib import Path

from shared.paths import PROJECT_ROOT, data_root

_ROOT = data_root()

DEFAULT_WAREHOUSE_DB = _ROOT / "ingestion" / "warehouse.db"
DEFAULT_REPORTS_DB = _ROOT / "mailback_aws" / "reports.db"
DEFAULT_DOWNLOADS_ROOT = _ROOT / "mailback_aws" / "downloads"
DEFAULT_LOGS_DIR = _ROOT / "ingestion" / "logs"
DEFAULT_KFINTECH_SCHEME_MASTER = _ROOT / "KFinTech_Scheme_Master.csv"

SCHEMA_DIR = PROJECT_ROOT / "databases" / "ingestion"
SCHEMA_FILES = (
    SCHEMA_DIR / "scheme_master.sql",
    SCHEMA_DIR / "investor_master.sql",
    SCHEMA_DIR / "aum_snapshots.sql",
    SCHEMA_DIR / "transactions.sql",
    SCHEMA_DIR / "ingestion_meta.sql",
)

REGISTRAR_CAMS = "CAMS"
REGISTRAR_KFINTECH = "KFINTECH"

INVALID_BROKER_CODES = frozenset({"", "NOT PROVIDED"})

CAMS_INVESTOR_REPORTS = ("WBR9",)
CAMS_TRANSACTION_REPORTS = ("WBR2",)
CAMS_AUM_REPORTS = ("WBR22",)
KF_INVESTOR_REPORTS_STAGE2 = ("MFSD211", "MFSD311")
KF_INVESTOR_REPORTS_STAGE3 = ("MFSD311", "MFSD211")
KF_TRANSACTION_REPORTS_STAGE2 = ("MFSD201",)
KF_TRANSACTION_REPORTS_STAGE3 = ("MFSD307",)
KF_AUM_REPORTS = ("MFSD203", "MFSD310")

TRANSACTION_REPORTS = (
    *CAMS_TRANSACTION_REPORTS,
    *KF_TRANSACTION_REPORTS_STAGE2,
    *KF_TRANSACTION_REPORTS_STAGE3,
)
AUM_REPORTS = (*CAMS_AUM_REPORTS, *KF_AUM_REPORTS)
COVERAGE_REPORTS = TRANSACTION_REPORTS + AUM_REPORTS

WAREHOUSE_REPORT_TYPES = (
    "WBR9",
    "WBR2",
    "WBR22",
    "MFSD211",
    "MFSD311",
    "MFSD201",
    "MFSD307",
    "MFSD203",
    "MFSD310",
)

EXCLUDED_REPORT_TYPES = frozenset({"WBR49", "MFSD243", "MFSD313"})


def is_valid_broker_code(broker_code: str | None) -> bool:
    if not broker_code:
        return False
    return broker_code.strip() not in INVALID_BROKER_CODES
