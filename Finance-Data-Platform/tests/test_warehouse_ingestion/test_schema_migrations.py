import sqlite3
import tempfile
import unittest
from pathlib import Path

from services.ingestion.warehouse.schema_migrations import run_warehouse_schema_migrations


class SchemaMigrationTests(unittest.TestCase):
    def test_migrates_load_column_and_normalizes_values(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "warehouse.db"
            conn = sqlite3.connect(db_path)
            conn.executescript(
                """
                CREATE TABLE aum_snapshots (
                    registrar TEXT NOT NULL,
                    folio_no TEXT NOT NULL,
                    prod_code TEXT NOT NULL,
                    broker_code TEXT NOT NULL,
                    report_date TEXT NOT NULL,
                    bal_units REAL,
                    aum REAL,
                    nav REAL,
                    last_source_message_id TEXT,
                    last_report_date TEXT,
                    created_at TEXT NOT NULL DEFAULT (datetime('now')),
                    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
                    PRIMARY KEY (registrar, folio_no, prod_code, broker_code, report_date)
                );

                CREATE TABLE transactions (
                    registrar TEXT NOT NULL,
                    amc_code TEXT NOT NULL,
                    folio_no TEXT NOT NULL,
                    prod_code TEXT NOT NULL,
                    trxn_no TEXT NOT NULL,
                    units REAL NOT NULL,
                    stt REAL,
                    load REAL,
                    trade_date TEXT,
                    last_report_date TEXT,
                    created_at TEXT NOT NULL DEFAULT (datetime('now')),
                    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
                    PRIMARY KEY (registrar, amc_code, folio_no, prod_code, trxn_no, units)
                );

                INSERT INTO aum_snapshots (
                    registrar, folio_no, prod_code, broker_code, report_date,
                    bal_units, aum, nav, last_report_date
                ) VALUES (
                    'CAMS', 'F1', 'P1', 'ARN-1', '19/05/2026',
                    1.234567, 100.99999, 10.55555, '20/05/2026'
                );

                INSERT INTO transactions (
                    registrar, amc_code, folio_no, prod_code, trxn_no, units,
                    stt, load, trade_date, last_report_date
                ) VALUES (
                    'CAMS', 'AMC1', 'F1', 'P1', 'TXN1', 2.345678,
                    0.123456, 1.111119, '19/05/2026', '19/05/2026'
                );
                """
            )
            conn.close()

            conn = sqlite3.connect(db_path)
            conn.row_factory = sqlite3.Row
            run_warehouse_schema_migrations(conn)
            conn.commit()
            conn.close()

            conn = sqlite3.connect(db_path)
            conn.row_factory = sqlite3.Row
            columns = {row[1] for row in conn.execute("PRAGMA table_info(transactions)").fetchall()}
            self.assertIn("exit_load", columns)
            self.assertNotIn("load", columns)

            txn = conn.execute(
                """
                SELECT stt, exit_load, trade_date, last_report_date
                FROM transactions
                WHERE trxn_no = 'TXN1'
                """
            ).fetchone()
            self.assertEqual(txn["stt"], 0.1235)
            self.assertEqual(txn["exit_load"], 1.1111)
            self.assertEqual(txn["trade_date"], "2026-05-19")
            self.assertEqual(txn["last_report_date"], "2026-05-19")

            aum = conn.execute(
                """
                SELECT report_date, last_report_date, bal_units, aum, nav
                FROM aum_snapshots
                WHERE folio_no = 'F1'
                """
            ).fetchone()
            self.assertEqual(aum["report_date"], "2026-05-19")
            self.assertEqual(aum["last_report_date"], "2026-05-20")
            self.assertEqual(aum["bal_units"], 1.2346)
            self.assertEqual(aum["aum"], 101.0)
            self.assertEqual(aum["nav"], 10.5556)

            version = conn.execute("PRAGMA user_version").fetchone()[0]
            self.assertEqual(version, 1)
            conn.close()


if __name__ == "__main__":
    unittest.main()
