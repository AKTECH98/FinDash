import sys
import sqlite3
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.ingestion.catalog.reports import (
    parse_report_date,
    select_longest_duration,
)
from services.ingestion.utils.coerce import as_text, pick_col
from services.ingestion.utils.dates import parse_report_date as dates_parse, report_date_to_iso
from services.ingestion.warehouse.connection import connect, ensure_schema
from services.ingestion.warehouse.investor_uid import derive_investor_uid, normalize_name


class TestInvestorUid(unittest.TestCase):
    def test_pan_holder(self):
        self.assertEqual(derive_investor_uid(pan_no="adupl7858c", guard_pan=None, investor_name="X"), "I-ADUPL7858C")

    def test_minor(self):
        uid = derive_investor_uid(pan_no="", guard_pan="ADUPL7858C", investor_name="Divyansh Lahane")
        self.assertEqual(uid, "G-ADUPL7858C-divyansh_lahane")

    def test_normalize_name(self):
        self.assertEqual(normalize_name("  Foo Bar!  "), "foo_bar")

    def test_exclude_no_identity(self):
        self.assertIsNone(derive_investor_uid(pan_no="", guard_pan="", investor_name=""))


class TestCoerce(unittest.TestCase):
    def test_as_text_strips(self):
        self.assertEqual(as_text("  abc  "), "abc")

    def test_pick_col_fallback(self):
        self.assertEqual(pick_col({"a": "1", "b": "2"}, "missing", "b"), "2")


class TestReportCatalog(unittest.TestCase):
    def test_parse_report_date(self):
        self.assertEqual(parse_report_date("19/05/2026"), datetime(2026, 5, 19))
        self.assertEqual(dates_parse("19/05/2026"), datetime(2026, 5, 19))
        self.assertIsNone(parse_report_date(""))

    def test_report_date_to_iso(self):
        self.assertEqual(report_date_to_iso("19/05/2026"), "2026-05-19")

    def test_longest_duration_broker_scoped(self):
        with tempfile.TemporaryDirectory() as tmp:
            reports_db = Path(tmp) / "reports.db"
            warehouse_db = Path(tmp) / "warehouse.db"
            conn_reports = sqlite3.connect(reports_db)
            conn_reports.executescript(
                """
                CREATE TABLE messages (
                    message_id TEXT PRIMARY KEY, deleted INTEGER DEFAULT 0,
                    mail_received_at TEXT
                );
                CREATE TABLE message_files (
                    message_id TEXT PRIMARY KEY, local_path TEXT
                );
                CREATE TABLE report_metadata (
                    message_id TEXT, report_no TEXT, broker_code TEXT,
                    from_date TEXT, to_date TEXT
                );
                """
            )
            conn_reports.executemany(
                "INSERT INTO messages VALUES (?, 0, ?)",
                [("m1", "2026-05-01"), ("m2", "2026-05-02"), ("m3", "2026-05-03")],
            )
            conn_reports.executemany(
                "INSERT INTO message_files VALUES (?, ?)",
                [("m1", "CAMS/a.dbf"), ("m2", "CAMS/b.dbf"), ("m3", "CAMS/c.dbf")],
            )
            conn_reports.executemany(
                """
                INSERT INTO report_metadata VALUES (?, 'WBR9', ?, ?, ?)
                """,
                [
                    ("m1", "ARN-A", "01/01/1990", "01/01/2000"),
                    ("m2", "ARN-B", "01/01/1990", "01/01/2020"),
                    ("m3", "ARN-A", "01/01/1990", "01/01/2010"),
                ],
            )
            conn_reports.commit()
            conn_reports.close()

            wh_conn = connect(warehouse_db)
            ensure_schema(wh_conn)

            result = select_longest_duration(
                reports_db, "ARN-A", ("WBR9",), warehouse_conn=wh_conn
            )
            wh_conn.close()
            self.assertIsNotNone(result)
            assert result is not None
            self.assertEqual(result.message_id, "m3")
            self.assertEqual(result.broker_code, "ARN-A")


if __name__ == "__main__":
    unittest.main()
