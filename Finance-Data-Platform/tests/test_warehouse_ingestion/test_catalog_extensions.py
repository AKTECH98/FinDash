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
    fetch_candidates_by_message_ids,
    list_report_files,
)
from services.ingestion.pipeline.config import OrchestratorConfig
from services.ingestion.pipeline.orchestrator import _filter_broker_pairs


class TestCatalogExtensions(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.reports_db = Path(self.tmp.name) / "reports.db"
        self.warehouse_db = Path(self.tmp.name) / "warehouse.db"
        self._seed_reports_db()
        self._seed_warehouse_db()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _seed_reports_db(self) -> None:
        conn = sqlite3.connect(self.reports_db)
        conn.executescript(
            """
            CREATE TABLE messages (
                message_id TEXT PRIMARY KEY, deleted INTEGER DEFAULT 0,
                mail_received_at TEXT
            );
            CREATE TABLE message_files (
                message_id TEXT PRIMARY KEY, local_path TEXT, filename TEXT
            );
            CREATE TABLE report_metadata (
                message_id TEXT, report_no TEXT, broker_code TEXT,
                from_date TEXT, to_date TEXT
            );
            """
        )
        conn.executemany(
            "INSERT INTO messages VALUES (?, 0, ?)",
            [("m1", "2026-05-01"), ("m2", "2026-05-02"), ("m3", "2026-05-03")],
        )
        conn.executemany(
            "INSERT INTO message_files VALUES (?, ?, ?)",
            [
                ("m1", "CAMS/a.dbf", "a.dbf"),
                ("m2", "CAMS/b.dbf", "b.dbf"),
                ("m3", "CAMS/c.dbf", "c.dbf"),
            ],
        )
        conn.executemany(
            "INSERT INTO report_metadata VALUES (?, ?, ?, ?, ?)",
            [
                ("m1", "WBR9", "ARN-A", "01/01/1990", "01/01/2000"),
                ("m2", "WBR2", "ARN-A", "01/01/1990", "01/01/2020"),
                ("m3", "WBR9", "ARN-B", "01/01/1990", "01/01/2010"),
            ],
        )
        conn.commit()
        conn.close()

    def _seed_warehouse_db(self) -> None:
        conn = sqlite3.connect(self.warehouse_db)
        conn.execute(
            """
            CREATE TABLE ingested_source_files (
                message_id TEXT PRIMARY KEY,
                registrar TEXT, broker_code TEXT, report_no TEXT,
                stage INTEGER, run_id TEXT, local_path TEXT,
                from_date TEXT, to_date TEXT, ingested_at TEXT
            )
            """
        )
        conn.execute(
            "INSERT INTO ingested_source_files VALUES ('m1', 'CAMS', 'ARN-A', 'WBR9', 2, 'r1', 'x', NULL, NULL, 'now')"
        )
        conn.commit()
        conn.close()

    def test_list_report_files_marks_ingested(self) -> None:
        wh_conn = sqlite3.connect(self.warehouse_db)
        try:
            rows = list_report_files(self.reports_db, warehouse_conn=wh_conn)
        finally:
            wh_conn.close()
        by_id = {row.message_id: row for row in rows}
        self.assertTrue(by_id["m1"].ingested)
        self.assertFalse(by_id["m2"].ingested)

    def test_list_report_files_filters_broker(self) -> None:
        rows = list_report_files(self.reports_db, broker_codes=("ARN-B",))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].message_id, "m3")

    def test_fetch_candidates_by_message_ids(self) -> None:
        wh_conn = sqlite3.connect(self.warehouse_db)
        try:
            rows = fetch_candidates_by_message_ids(
                self.reports_db,
                ("m1", "m2"),
                warehouse_conn=wh_conn,
            )
        finally:
            wh_conn.close()
        self.assertEqual([row.message_id for row in rows], ["m2"])


class TestOrchestratorConfig(unittest.TestCase):
    def test_effective_brokers_merges(self) -> None:
        config = OrchestratorConfig(broker="ARN-1", brokers=("ARN-2",))
        self.assertEqual(config.effective_brokers(), frozenset({"ARN-1", "ARN-2"}))

    def test_effective_stages_from_stage(self) -> None:
        config = OrchestratorConfig(stage=2)
        self.assertEqual(config.effective_stages(), (2,))

    def test_filter_broker_pairs(self) -> None:
        pairs = [("CAMS", "ARN-A"), ("CAMS", "ARN-B"), ("KFINTECH", "ARN-A")]
        config = OrchestratorConfig(brokers=("ARN-A",), registrar="CAMS")
        filtered = _filter_broker_pairs(pairs, config)
        self.assertEqual(filtered, [("CAMS", "ARN-A")])


if __name__ == "__main__":
    unittest.main()
