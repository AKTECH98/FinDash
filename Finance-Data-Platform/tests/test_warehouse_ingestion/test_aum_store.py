import sys
import sqlite3
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.ingestion.catalog.reports import select_incremental_aum
from services.ingestion.config import REGISTRAR_CAMS
from services.ingestion.loaders.cams.aum import map_wbr22_dataframe
from services.ingestion.utils.dates import report_date_to_iso
from services.ingestion.warehouse.aum_store import AumRow, upsert_aum_snapshots
from services.ingestion.warehouse.connection import connect, ensure_schema, utc_now_iso


class TestAumStore(unittest.TestCase):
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
        self.conn.execute(
            """
            INSERT INTO investors (investor_uid, investor_name, created_at, updated_at)
            VALUES ('I-TEST', 'Alice', ?, ?)
            """,
            (ts, ts),
        )
        self.conn.execute(
            """
            INSERT INTO folios (registrar, folio_no, investor_uid, created_at, updated_at)
            VALUES (?, '123', 'I-TEST', ?, ?)
            """,
            (REGISTRAR_CAMS, ts, ts),
        )
        self.conn.execute(
            """
            INSERT INTO folio_schemes (
                registrar, folio_no, prod_code, broker_code, created_at, updated_at
            ) VALUES (?, '123', 'P001', 'ARN-1', ?, ?)
            """,
            (REGISTRAR_CAMS, ts, ts),
        )
        self.conn.commit()

    def tearDown(self) -> None:
        self.conn.close()
        self.tmp.cleanup()

    def test_historical_dates_retained(self) -> None:
        row1 = AumRow(
            registrar=REGISTRAR_CAMS,
            folio_no="123",
            prod_code="P001",
            broker_code="ARN-1",
            report_date="2026-01-01",
            bal_units=10.0,
            aum=1000.0,
            nav=100.0,
        )
        row2 = AumRow(
            registrar=REGISTRAR_CAMS,
            folio_no="123",
            prod_code="P001",
            broker_code="ARN-1",
            report_date="2026-06-01",
            bal_units=12.0,
            aum=1200.0,
            nav=100.0,
        )
        upsert_aum_snapshots(self.conn, [row1], source_message_id="m1")
        upsert_aum_snapshots(self.conn, [row2], source_message_id="m2")
        count = self.conn.execute("SELECT COUNT(*) FROM aum_snapshots").fetchone()[0]
        self.assertEqual(count, 2)

    def test_same_pk_updates(self) -> None:
        row = AumRow(
            registrar=REGISTRAR_CAMS,
            folio_no="123",
            prod_code="P001",
            broker_code="ARN-1",
            report_date="2026-01-01",
            bal_units=10.0,
            aum=1000.0,
        )
        upsert_aum_snapshots(self.conn, [row], source_message_id="m1")
        row2 = AumRow(
            registrar=REGISTRAR_CAMS,
            folio_no="123",
            prod_code="P001",
            broker_code="ARN-1",
            report_date="2026-01-01",
            bal_units=11.0,
            aum=1100.0,
        )
        result = upsert_aum_snapshots(self.conn, [row2], source_message_id="m2")
        self.assertEqual(result.rows_updated, 1)
        aum = self.conn.execute(
            "SELECT aum FROM aum_snapshots WHERE report_date = '2026-01-01'"
        ).fetchone()[0]
        self.assertEqual(aum, 1100.0)


class TestCamsAumMapping(unittest.TestCase):
    def test_asset_date_parsing(self) -> None:
        import pandas as pd

        df = pd.DataFrame(
            [
                {
                    "product": "P001",
                    "folio": "123",
                    "brok_dlr_c": "ARN-1",
                    "units": 10.0,
                    "closing_as": 1000.0,
                    "nav": 100.0,
                    "asset_date": "19-May-2026",
                }
            ]
        )
        rows = map_wbr22_dataframe(df, broker_code="ARN-1")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].report_date, "2026-05-19")
        self.assertEqual(report_date_to_iso("19-May-2026"), "2026-05-19")


class TestSelectIncrementalAum(unittest.TestCase):
    def test_includes_null_to_date_when_mail_received_after_since(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            reports_db = Path(tmp) / "reports.db"
            conn = sqlite3.connect(reports_db)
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
            conn.execute(
                "INSERT INTO messages VALUES ('m1', 0, '2026-06-01T10:00:00Z')"
            )
            conn.execute(
                "INSERT INTO message_files VALUES ('m1', 'KF/a.csv', 'a.csv')"
            )
            conn.execute(
                "INSERT INTO report_metadata VALUES ('m1', 'MFSD203', 'ARN-A', NULL, NULL)"
            )
            conn.commit()
            conn.close()

            wh_conn = connect(Path(tmp) / "warehouse.db")
            ensure_schema(wh_conn)
            wh_conn.execute(
                "INSERT INTO brokers (registrar, broker_code, created_at) VALUES ('KFINTECH', 'ARN-A', datetime('now'))"
            )
            wh_conn.execute(
                """
                INSERT INTO broker_sync_state (
                    registrar, broker_code, aum_last_to_date, updated_at
                ) VALUES ('KFINTECH', 'ARN-A', '2026-05-01', datetime('now'))
                """
            )
            wh_conn.commit()

            result = select_incremental_aum(
                reports_db,
                "ARN-A",
                ("MFSD203",),
                "2026-05-15",
                warehouse_conn=wh_conn,
            )
            wh_conn.close()
            self.assertEqual(len(result), 1)
            self.assertEqual(result[0].message_id, "m1")


if __name__ == "__main__":
    unittest.main()
