import sys
import sqlite3
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.ingestion.config import REGISTRAR_CAMS
from services.ingestion.logging.run_logger import RunLogger
from services.ingestion.pipeline.broker_state import is_already_ingested
from services.ingestion.warehouse.connection import connect, ensure_schema, utc_now_iso
from services.ingestion.warehouse.investor_store import (
    FolioData,
    FolioSchemeData,
    InvestorData,
    upsert_investor_bundle,
)


class TestInvestorUpsert(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "warehouse.db"
        self.conn = connect(self.db_path)
        ensure_schema(self.conn)
        ts = utc_now_iso()
        self.conn.execute(
            """
            INSERT INTO amc (registrar, amc_code, amc_name, created_at, updated_at)
            VALUES (?, 'P', 'Test AMC', ?, ?)
            """,
            (REGISTRAR_CAMS, ts, ts),
        )
        self.conn.execute(
            """
            INSERT INTO schemes (
                registrar, prod_code, amc_code, scheme_code, scheme_name,
                asset_class, isin_no, created_at, updated_at
            ) VALUES (?, 'P001', 'P', '001', 'Scheme', NULL, NULL, ?, ?)
            """,
            (REGISTRAR_CAMS, ts, ts),
        )
        self.conn.commit()

    def tearDown(self) -> None:
        self.conn.close()
        self.tmp.cleanup()

    def test_latest_report_wins(self):
        investor = InvestorData(
            investor_uid="I-ABCDE1234F",
            investor_name="Alice",
            pan_no="ABCDE1234F",
        )
        folio = FolioData(folio_no="123", investor=investor)
        schemes = [FolioSchemeData(folio_no="123", prod_code="P001", broker_code="ARN-1")]

        upsert_investor_bundle(
            self.conn,
            registrar=REGISTRAR_CAMS,
            source_message_id="msg1",
            report_date="2026-01-01",
            broker_code="ARN-1",
            folios={"123": folio},
            folio_schemes=schemes,
            joint_holders=[],
            nominees=[],
        )

        investor2 = InvestorData(
            investor_uid="I-ABCDE1234F",
            investor_name="Alice Updated",
            pan_no="ABCDE1234F",
        )
        folio2 = FolioData(folio_no="123", investor=investor2)
        upsert_investor_bundle(
            self.conn,
            registrar=REGISTRAR_CAMS,
            source_message_id="msg2",
            report_date="2026-06-01",
            broker_code="ARN-1",
            folios={"123": folio2},
            folio_schemes=schemes,
            joint_holders=[],
            nominees=[],
        )

        row = self.conn.execute(
            "SELECT investor_name FROM investors WHERE investor_uid = 'I-ABCDE1234F'"
        ).fetchone()
        self.assertEqual(row[0], "Alice Updated")

        conflicts = self.conn.execute(
            "SELECT COUNT(*) FROM investor_field_conflicts"
        ).fetchone()[0]
        self.assertEqual(conflicts, 1)


class TestIngestedFiles(unittest.TestCase):
    def test_mark_ingested(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "warehouse.db"
            conn = connect(db_path)
            ensure_schema(conn)
            logger = RunLogger(conn=conn, stage=2)
            logger.mark_ingested_file(
                message_id="abc",
                registrar="CAMS",
                broker_code="ARN-1",
                report_no="WBR9",
                stage=2,
                local_path="x.dbf",
                from_date="01/01/1990",
                to_date="01/01/2020",
            )
            self.assertTrue(is_already_ingested(conn, "abc"))
            self.assertFalse(is_already_ingested(conn, "xyz"))
            logger.finish()
            conn.close()


if __name__ == "__main__":
    unittest.main()
