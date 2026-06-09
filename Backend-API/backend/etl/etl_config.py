"""ETL paths and constants."""

import os
from pathlib import Path

from backend.paths import data_root

_DATA = data_root()
CAMS_DIR = _DATA / "mailback_aws" / "downloads" / "CAMS" / "extracted"
KFINTECH_DIR = _DATA / "mailback_aws" / "downloads" / "KFINTECH" / "extracted"
DOWNLOADS_DIR = _DATA / "mailback_aws" / "downloads"
WAREHOUSE_DB = Path(
    os.environ.get("WAREHOUSE_DB_PATH", str(_DATA / "ingestion" / "warehouse.db"))
)
REPORTS_DB = Path(
    os.environ.get(
        "REPORTS_DB_PATH",
        str(_DATA / "mailback_aws" / "reports.db"),
    )
)

# Legacy — kept for is_period_bulk flag on FileRecord
PERIOD_BULK_REPORT_NOS = frozenset({"MFSD201", "MFSD211", "MFSD243", "MFSD203", "MFSD313"})

KFINTECH_STAGE1_REPORTS = frozenset({"MFSD201", "MFSD203", "MFSD211", "MFSD243"})
KFINTECH_STAGE2_REPORTS = frozenset({"MFSD307", "MFSD310", "MFSD311", "MFSD313"})
KFINTECH_STAGE1_ORDER = ["MFSD201", "MFSD211", "MFSD243", "MFSD203"]

CAMS_STAGE_REPORTS = frozenset({"WBR2", "WBR9", "WBR22", "WBR49"})
CAMS_STAGE1_ORDER = ["WBR9", "WBR2", "WBR22", "WBR49"]

CAMS_PARSER_TO_REPORT_NO = {
    "R2": "WBR2",
    "R4": "WBR4",
    "R9": "WBR9",
    "R22": "WBR22",
    "R39": "WBR39",
    "R49": "WBR49",
}
