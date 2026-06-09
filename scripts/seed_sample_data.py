#!/usr/bin/env python3
"""Create synthetic sample-data/ SQLite databases for the public FinDash demo."""

from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WAREHOUSE_SCHEMA = ROOT / "Backend-API" / "database" / "warehouse_schema.sql"
MAILBACK_SCHEMA = ROOT / "Finance-Data-Platform" / "databases" / "mailback" / "schema.sql"
SAMPLE_ROOT = ROOT / "sample-data"
WAREHOUSE_DB = SAMPLE_ROOT / "ingestion" / "warehouse.db"
REPORTS_DB = SAMPLE_ROOT / "mailback_aws" / "reports.db"

TODAY = date.today()
REPORT_DATE = (TODAY - timedelta(days=7)).isoformat()
SNAPSHOT_DATE = (TODAY - timedelta(days=14)).isoformat()


def apply_schema(conn: sqlite3.Connection, schema_path: Path) -> None:
    conn.executescript(schema_path.read_text())
    conn.commit()


def seed_warehouse(conn: sqlite3.Connection) -> None:
    schemes = [
        ("CAMS", "HDFC", "HDFC Asset Management", "HDFCEQ", "HDFC Flexi Cap Fund", "Equity", "INF179K01BL4"),
        ("CAMS", "ICICI", "ICICI Prudential AMC", "ICICIDT", "ICICI Prudential Corporate Bond", "Debt", "INF109K01VQ1"),
        ("KFINTECH", "SBI", "SBI Funds Management", "SBIBLU", "SBI Bluechip Fund", "Equity", "INF200K01UT3"),
    ]
    for row in schemes:
        conn.execute(
            """
            INSERT INTO scheme_master (registrar, amc_code, amc_name, scheme_code, scheme_name, scheme_type, isin)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            row,
        )

    clients = [
        ("CAMS", "cams-uid-001", "FAKEPAN0001", "Demo Investor One", "demo1@example.com", "9876500001", "Mumbai", "ARN-111"),
        ("CAMS", "cams-uid-002", "FAKEPAN0002", "Demo Investor Two", "demo2@example.com", "9876500002", "Pune", "ARN-111"),
        ("CAMS", "cams-uid-003", "FAKEPAN0003", "Demo Investor Three", "demo3@example.com", "9876500003", "Delhi", "ARN-222"),
        ("KFINTECH", "kfin-uid-001", "FAKEPAN0004", "Demo Investor Four", "demo4@example.com", "9876500004", "Bengaluru", "ARN-222"),
        ("KFINTECH", "kfin-uid-002", "FAKEPAN0005", "Demo Investor Five", "demo5@example.com", "9876500005", "Chennai", "ARN-111"),
    ]
    for registrar, uid, pan, name, email, mobile, city, _arn in clients:
        conn.execute(
            """
            INSERT INTO client_master (registrar, client_uid, pan, investor_name, email, mobile, city, state)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'Demo State')
            """,
            (registrar, uid, pan, name, email, mobile, city),
        )

    portfolios = [
        ("CAMS", "FOL001", "cams-uid-001", "FAKEPAN0001", "Demo Investor One", "HDFCEQ", "HDFC Flexi Cap Fund", "HDFC", "ARN-111", 1200.5, 185000.0, 154.1, REPORT_DATE, "Mumbai"),
        ("CAMS", "FOL002", "cams-uid-002", "FAKEPAN0002", "Demo Investor Two", "ICICIDT", "ICICI Prudential Corporate Bond", "ICICI", "ARN-111", 5000.0, 525000.0, 105.0, REPORT_DATE, "Pune"),
        ("CAMS", "FOL003", "cams-uid-003", "FAKEPAN0003", "Demo Investor Three", "HDFCEQ", "HDFC Flexi Cap Fund", "HDFC", "ARN-222", 800.0, 123280.0, 154.1, REPORT_DATE, "Delhi"),
        ("KFINTECH", "KF001", "kfin-uid-001", "FAKEPAN0004", "Demo Investor Four", "SBIBLU", "SBI Bluechip Fund", "SBI", "ARN-222", 2200.0, 198000.0, 90.0, REPORT_DATE, "Bengaluru"),
        ("KFINTECH", "KF002", "kfin-uid-002", "FAKEPAN0005", "Demo Investor Five", "SBIBLU", "SBI Bluechip Fund", "SBI", "ARN-111", 1500.0, 135000.0, 90.0, REPORT_DATE, "Chennai"),
    ]
    for row in portfolios:
        conn.execute(
            """
            INSERT INTO portfolios (
                registrar, folio_no, client_uid, pan, investor_name, scheme_code, scheme_name,
                amc_code, broker_code, closing_units, current_value, nav, report_date, city
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            row,
        )

    for row in portfolios:
        conn.execute(
            """
            INSERT INTO aum_snapshots (
                registrar, snapshot_date, broker_code, folio_no, client_uid, pan, investor_name,
                scheme_code, scheme_name, amc_code, units, nav, value, city
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                row[0], SNAPSHOT_DATE, row[8], row[1], row[2], row[3], row[4],
                row[5], row[6], row[7], row[9], row[11], row[10] * 0.95, row[13],
            ),
        )

    txn_types = ["Purchase", "SIP", "Redemption", "Switch-In", "Switch-Out"]
    txn_id = 1
    for i in range(20):
        client = clients[i % len(clients)]
        registrar, uid, pan, name, *_rest = client
        arn = _rest[-1] if len(_rest) > 3 else "ARN-111"
        scheme = schemes[i % len(schemes)]
        trade = (TODAY - timedelta(days=i * 3 + 1)).isoformat()
        amount = 5000 + (i * 750)
        conn.execute(
            """
            INSERT INTO transactions (
                registrar, folio_no, client_uid, pan, investor_name, scheme_code, scheme_name,
                amc_code, broker_code, trxn_type, trade_date, post_date, units, nav, amount, trxn_no
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                registrar,
                f"FOL{txn_id:03d}",
                uid,
                pan,
                name,
                scheme[3],
                scheme[4],
                scheme[1],
                arn,
                txn_types[i % len(txn_types)],
                trade,
                trade,
                round(amount / 100.0, 4),
                100.0,
                amount,
                f"DEMO-TXN-{txn_id:04d}",
            ),
        )
        txn_id += 1

    conn.execute(
        """
        INSERT INTO etl_runs (started_at, completed_at, status, files_processed, rows_inserted, details)
        VALUES (?, ?, 'success', 3, 45, 'Synthetic demo seed')
        """,
        (TODAY.isoformat(), TODAY.isoformat()),
    )
    conn.commit()


def seed_reports(conn: sqlite3.Connection) -> None:
    messages = [
        (
            "msg-cams-demo",
            "CAMS WBR39 Demo Report",
            f"{TODAY.isoformat()}T05:00:00Z",
            "donotreply@camsonline.com",
            "dist@example.com",
            "CAMS",
            "extracted",
            "WBR39",
            "WBR39. Scheme details",
            "ARN-111",
        ),
        (
            "msg-kfin-demo",
            "KFintech MFSD Demo Report",
            f"{(TODAY - timedelta(days=1)).isoformat()}T05:00:00Z",
            "distributorcare@kfintech.com",
            "other@example.com",
            "KFINTECH",
            "downloaded",
            "WBR9",
            "KFintech transaction report",
            "ARN-222",
        ),
        (
            "msg-cams-fail",
            "CAMS report download failed",
            f"{(TODAY - timedelta(days=2)).isoformat()}T05:00:00Z",
            "donotreply@camsonline.com",
            "dist@example.com",
            "CAMS",
            "failed",
            "WBR39",
            "WBR39. Scheme details",
            "ARN-111",
        ),
    ]
    for (
        message_id,
        subject,
        received_at,
        sender,
        gmail_to,
        origin,
        status,
        report_no,
        report_title,
        broker_code,
    ) in messages:
        conn.execute(
            """
            INSERT INTO messages (
                message_id, subject, mail_received_at, gmail_sender, gmail_to,
                file_origin, download_status, snippet
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                message_id,
                subject,
                received_at,
                sender,
                gmail_to,
                origin,
                status,
                f"Synthetic demo message for {report_no}",
            ),
        )
        conn.execute(
            """
            INSERT INTO report_metadata (
                message_id, report_no, report_title, broker_code, from_date, to_date
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                message_id,
                report_no,
                report_title,
                broker_code,
                "01/01/2026",
                "31/01/2026",
            ),
        )

    conn.execute(
        """
        INSERT INTO pipeline_runs (
            run_id, source, started_at, finished_at, status, total_scanned, total_downloaded, total_failed
        ) VALUES ('demo-run-001', 'lambda', ?, ?, 'success', 3, 2, 1)
        """,
        (f"{TODAY.isoformat()}T04:00:00Z", f"{TODAY.isoformat()}T04:05:00Z"),
    )
    for message_id, eligible, failed in [
        ("msg-cams-demo", 1, 0),
        ("msg-kfin-demo", 1, 0),
        ("msg-cams-fail", 1, 1),
    ]:
        conn.execute(
            """
            INSERT INTO run_messages (run_id, message_id, eligible, failed)
            VALUES ('demo-run-001', ?, ?, ?)
            """,
            (message_id, eligible, failed),
        )
    conn.commit()


def main() -> None:
    SAMPLE_ROOT.mkdir(parents=True, exist_ok=True)
    (SAMPLE_ROOT / "ingestion").mkdir(parents=True, exist_ok=True)
    (SAMPLE_ROOT / "mailback_aws").mkdir(parents=True, exist_ok=True)

    if WAREHOUSE_DB.exists():
        WAREHOUSE_DB.unlink()
    if REPORTS_DB.exists():
        REPORTS_DB.unlink()

    with sqlite3.connect(WAREHOUSE_DB) as wh:
        apply_schema(wh, WAREHOUSE_SCHEMA)
        seed_warehouse(wh)

    with sqlite3.connect(REPORTS_DB) as rp:
        apply_schema(rp, MAILBACK_SCHEMA)
        seed_reports(rp)

    print(f"Created {WAREHOUSE_DB}")
    print(f"Created {REPORTS_DB}")
    print("Synthetic demo data ready. Symlink: ln -sf sample-data data")


if __name__ == "__main__":
    main()
