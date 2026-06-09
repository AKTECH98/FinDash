"""
warehouse_db.py — SQLite warehouse database manager.
Handles schema creation and all upsert operations.
"""

import os
import sqlite3
import logging
from pathlib import Path
from datetime import datetime
from typing import Any

from backend.broker_code import normalize_broker_code, sql_valid_broker_clause
from backend.paths import PROJECT_ROOT, data_root

logger = logging.getLogger(__name__)

WAREHOUSE_DB = Path(
    os.environ.get("WAREHOUSE_DB_PATH", str(data_root() / "ingestion" / "warehouse.db"))
)
SCHEMA_FILE = PROJECT_ROOT / "database" / "warehouse_schema.sql"


def get_connection(db_path: Path | str | None = None) -> sqlite3.Connection:
    """Return a WAL-mode SQLite connection to the warehouse."""
    path = Path(db_path) if db_path else WAREHOUSE_DB
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn


def _column_exists(conn: sqlite3.Connection, table: str, column: str) -> bool:
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return any(r[1] == column for r in rows)


def _migrate_broker_code_columns(conn: sqlite3.Connection) -> None:
    """Add broker_code to tables created before multi-ARN support."""
    for table in ("sip_register", "capital_gains"):
        if not _column_exists(conn, table, "broker_code"):
            conn.execute(f"ALTER TABLE {table} ADD COLUMN broker_code TEXT")
            logger.info("Added broker_code column to %s", table)
    for table, col in (
        ("transactions", "broker_code"),
        ("portfolios", "broker_code"),
        ("aum_snapshots", "broker_code"),
        ("capital_gains", "broker_code"),
        ("sip_register", "broker_code"),
    ):
        idx = f"idx_{table}_{col.replace('_', '')}"
        conn.execute(
            f"CREATE INDEX IF NOT EXISTS {idx} ON {table}({col})"
        )


def _table_exists(conn: sqlite3.Connection, table: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (table,),
    ).fetchone()
    return row is not None


def _migrate_etl_ingested_files(conn: sqlite3.Connection) -> None:
    """Ensure etl_ingested_files exists on older warehouse DBs."""
    if _table_exists(conn, "etl_ingested_files"):
        return
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS etl_ingested_files (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            registrar       TEXT    NOT NULL,
            report_no       TEXT,
            file_path       TEXT    NOT NULL,
            checksum        TEXT    NOT NULL,
            byte_size       INTEGER,
            from_date       TEXT,
            to_date         TEXT,
            sort_date       TEXT,
            date_source     TEXT,
            ingest_phase    TEXT    NOT NULL,
            etl_run_id      INTEGER,
            rows_affected   INTEGER DEFAULT 0,
            ingested_at     TEXT    NOT NULL DEFAULT (datetime('now')),
            UNIQUE(registrar, file_path, checksum)
        );
        CREATE INDEX IF NOT EXISTS idx_etl_ingested_path
            ON etl_ingested_files(registrar, file_path);
        CREATE INDEX IF NOT EXISTS idx_etl_ingested_run
            ON etl_ingested_files(etl_run_id);
    """)
    logger.info("Created etl_ingested_files table.")


def _migrate_client_identity_columns(conn: sqlite3.Connection) -> None:
    """Add client_uid / guardian_pan / pan_status to warehouse tables."""
    specs: dict[str, list[tuple[str, str]]] = {
        "client_master": [
            ("client_uid", "TEXT"),
            ("guardian_pan", "TEXT"),
            ("pan_status", "TEXT DEFAULT 'ok'"),
        ],
        "portfolios": [
            ("client_uid", "TEXT"),
            ("guardian_pan", "TEXT"),
            ("pan_status", "TEXT DEFAULT 'ok'"),
        ],
        "aum_snapshots": [
            ("client_uid", "TEXT"),
            ("guardian_pan", "TEXT"),
        ],
        "transactions": [
            ("client_uid", "TEXT"),
            ("guardian_pan", "TEXT"),
        ],
        "sip_register": [
            ("client_uid", "TEXT"),
            ("guardian_pan", "TEXT"),
        ],
        "capital_gains": [
            ("client_uid", "TEXT"),
            ("guardian_pan", "TEXT"),
        ],
    }
    for table, cols in specs.items():
        if not _table_exists(conn, table):
            continue
        for col, typedef in cols:
            if not _column_exists(conn, table, col):
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typedef}")
                logger.info("Added %s.%s", table, col)

    if _table_exists(conn, "client_master"):
        ddl = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='client_master'"
        ).fetchone()
        if ddl and ddl[0]:
            norm = ddl[0].replace(" ", "").upper()
            has_pan_unique = "UNIQUE(REGISTRAR,PAN)" in norm
            has_uid_unique = "UNIQUE(REGISTRAR,CLIENT_UID)" in norm
            if has_pan_unique and not has_uid_unique:
                _rebuild_client_master_for_uid(conn)

    for idx_sql in (
        "CREATE INDEX IF NOT EXISTS idx_client_master_uid ON client_master(client_uid)",
        "CREATE INDEX IF NOT EXISTS idx_portfolios_client_uid ON portfolios(client_uid)",
        "CREATE INDEX IF NOT EXISTS idx_transactions_client_uid ON transactions(client_uid)",
    ):
        conn.execute(idx_sql)


def _rebuild_client_master_for_uid(conn: sqlite3.Connection) -> None:
    """Replace UNIQUE(registrar, pan) with UNIQUE(registrar, client_uid)."""
    logger.info("Rebuilding client_master for client_uid uniqueness")
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS client_master_new (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            registrar       TEXT    NOT NULL,
            client_uid      TEXT    NOT NULL,
            pan             TEXT,
            guardian_pan    TEXT,
            pan_status      TEXT    NOT NULL DEFAULT 'ok',
            investor_name   TEXT    NOT NULL,
            email           TEXT,
            mobile          TEXT,
            address1        TEXT,
            address2        TEXT,
            address3        TEXT,
            city            TEXT,
            state           TEXT,
            pincode         TEXT,
            date_of_birth   TEXT,
            tax_status      TEXT,
            occupation      TEXT,
            bank_name       TEXT,
            bank_account    TEXT,
            bank_ifsc       TEXT,
            nominee_name    TEXT,
            kyc_status      TEXT,
            ingested_at     TEXT    NOT NULL DEFAULT (datetime('now')),
            UNIQUE(registrar, client_uid)
        );
        INSERT INTO client_master_new (
            id, registrar, client_uid, pan, guardian_pan, pan_status,
            investor_name, email, mobile, address1, address2, address3,
            city, state, pincode, date_of_birth, tax_status, occupation,
            bank_name, bank_account, bank_ifsc, nominee_name, kyc_status, ingested_at
        )
        SELECT
            id, registrar,
            COALESCE(NULLIF(client_uid, ''), 'P-' || UPPER(REPLACE(pan, ' ', ''))),
            pan, guardian_pan, COALESCE(pan_status, 'ok'),
            investor_name, email, mobile, address1, address2, address3,
            city, state, pincode, date_of_birth, tax_status, occupation,
            bank_name, bank_account, bank_ifsc, nominee_name, kyc_status, ingested_at
        FROM client_master;
        DROP TABLE client_master;
        ALTER TABLE client_master_new RENAME TO client_master;
    """)


def backfill_client_identity(conn: sqlite3.Connection) -> int:
    """Resolve client_uid on fact tables and client_master from PAN/guardian/name."""
    from backend.etl.client_identity import attach_identity

    updated = 0
    if not _table_exists(conn, "client_master"):
        return 0

    for table in (
        "client_master",
        "portfolios",
        "aum_snapshots",
        "transactions",
        "sip_register",
        "capital_gains",
    ):
        if not _table_exists(conn, table) or not _column_exists(conn, table, "client_uid"):
            continue
        folio_sel = ", folio_no" if _column_exists(conn, table, "folio_no") else ", '' AS folio_no"
        tax_sel = ", tax_status" if _column_exists(conn, table, "tax_status") else ", '' AS tax_status"
        guard_sel = ", guardian_pan" if _column_exists(conn, table, "guardian_pan") else ", '' AS guardian_pan"
        rows = conn.execute(
            f"""
            SELECT id, registrar, pan, investor_name {folio_sel} {tax_sel} {guard_sel}
            FROM {table}
            WHERE client_uid IS NULL OR client_uid = ''
            """,
        ).fetchall()
        for row in rows:
            d = {
                "registrar": row["registrar"],
                "pan": row["pan"] or "",
                "guardian_pan": row["guardian_pan"] if "guardian_pan" in row.keys() else "",
                "investor_name": row["investor_name"] or "",
                "tax_status": row["tax_status"] if "tax_status" in row.keys() else "",
                "folio_no": row["folio_no"] if "folio_no" in row.keys() else "",
            }
            attach_identity(d, seq=row["id"])
            if _column_exists(conn, table, "pan_status"):
                conn.execute(
                    f"""
                    UPDATE {table}
                    SET client_uid = ?, guardian_pan = ?, pan_status = ?
                    WHERE id = ?
                    """,
                    (d["client_uid"], d["guardian_pan"], d.get("pan_status", "ok"), row["id"]),
                )
            else:
                conn.execute(
                    f"""
                    UPDATE {table}
                    SET client_uid = ?, guardian_pan = ?
                    WHERE id = ?
                    """,
                    (d["client_uid"], d["guardian_pan"], row["id"]),
                )
            updated += 1

    conn.commit()
    if updated:
        logger.info("Backfilled client_uid on %d rows", updated)
    return updated


def remap_g_client_uids_to_pan(conn: sqlite3.Connection) -> int:
    """Remap G-{guardian}-{name} to P-{pan} when own PAN is valid; drop duplicate G- master rows."""
    from backend.etl.client_identity import attach_identity, is_valid_pan

    updated = 0
    orphans: list = []
    fact_tables = (
        "portfolios",
        "aum_snapshots",
        "transactions",
        "sip_register",
        "capital_gains",
    )
    for table in fact_tables:
        if not _table_exists(conn, table) or not _column_exists(conn, table, "client_uid"):
            continue
        folio_sel = ", folio_no" if _column_exists(conn, table, "folio_no") else ", '' AS folio_no"
        tax_sel = ", tax_status" if _column_exists(conn, table, "tax_status") else ", '' AS tax_status"
        guard_sel = ", guardian_pan" if _column_exists(conn, table, "guardian_pan") else ", '' AS guardian_pan"
        rows = conn.execute(
            f"""
            SELECT id, registrar, pan, investor_name, client_uid {folio_sel} {tax_sel} {guard_sel}
            FROM {table}
            WHERE client_uid LIKE 'G-%'
            """,
        ).fetchall()
        for row in rows:
            pan = row["pan"] or ""
            if not is_valid_pan(pan):
                continue
            d = {
                "registrar": row["registrar"],
                "pan": pan,
                "guardian_pan": row["guardian_pan"] if "guardian_pan" in row.keys() else "",
                "investor_name": row["investor_name"] or "",
                "tax_status": row["tax_status"] if "tax_status" in row.keys() else "",
                "folio_no": row["folio_no"] if "folio_no" in row.keys() else "",
            }
            attach_identity(d, seq=row["id"])
            new_uid = d["client_uid"]
            if not new_uid.startswith("P-") or new_uid == row["client_uid"]:
                continue
            if _column_exists(conn, table, "pan_status"):
                conn.execute(
                    f"""
                    UPDATE {table}
                    SET client_uid = ?, guardian_pan = ?, pan_status = ?
                    WHERE id = ?
                    """,
                    (new_uid, d["guardian_pan"], d.get("pan_status", "ok"), row["id"]),
                )
            else:
                conn.execute(
                    f"""
                    UPDATE {table}
                    SET client_uid = ?, guardian_pan = ?
                    WHERE id = ?
                    """,
                    (new_uid, d["guardian_pan"], row["id"]),
                )
            updated += 1

    if _table_exists(conn, "client_master") and _column_exists(conn, "client_master", "client_uid"):
        orphans = conn.execute(
            """
            SELECT g.id
            FROM client_master g
            WHERE g.client_uid LIKE 'G-%'
              AND g.pan IS NOT NULL AND TRIM(g.pan) != ''
              AND EXISTS (
                SELECT 1 FROM client_master p
                WHERE p.registrar = g.registrar
                  AND p.client_uid = 'P-' || UPPER(REPLACE(g.pan, ' ', ''))
              )
            """,
        ).fetchall()
        for row in orphans:
            conn.execute("DELETE FROM client_master WHERE id = ?", (row["id"],))

        guard_sel = (
            ", guardian_pan"
            if _column_exists(conn, "client_master", "guardian_pan")
            else ", '' AS guardian_pan"
        )
        tax_sel = (
            ", tax_status"
            if _column_exists(conn, "client_master", "tax_status")
            else ", '' AS tax_status"
        )
        remaining = conn.execute(
            f"""
            SELECT id, registrar, pan, investor_name, client_uid {tax_sel} {guard_sel}
            FROM client_master
            WHERE client_uid LIKE 'G-%'
            """,
        ).fetchall()
        for row in remaining:
            pan = row["pan"] or ""
            if not is_valid_pan(pan):
                continue
            d = {
                "registrar": row["registrar"],
                "pan": pan,
                "guardian_pan": row["guardian_pan"] if "guardian_pan" in row.keys() else "",
                "investor_name": row["investor_name"] or "",
                "tax_status": row["tax_status"] if "tax_status" in row.keys() else "",
                "folio_no": "",
            }
            attach_identity(d, seq=row["id"])
            new_uid = d["client_uid"]
            if not new_uid.startswith("P-") or new_uid == row["client_uid"]:
                continue
            conflict = conn.execute(
                """
                SELECT id FROM client_master
                WHERE registrar = ? AND client_uid = ? AND id != ?
                """,
                (row["registrar"], new_uid, row["id"]),
            ).fetchone()
            if conflict:
                conn.execute("DELETE FROM client_master WHERE id = ?", (row["id"],))
                orphans.append(row)
            elif _column_exists(conn, "client_master", "pan_status"):
                conn.execute(
                    """
                    UPDATE client_master
                    SET client_uid = ?, guardian_pan = ?, pan_status = ?
                    WHERE id = ?
                    """,
                    (new_uid, d["guardian_pan"], d.get("pan_status", "ok"), row["id"]),
                )
                updated += 1
            else:
                conn.execute(
                    """
                    UPDATE client_master
                    SET client_uid = ?, guardian_pan = ?
                    WHERE id = ?
                    """,
                    (new_uid, d["guardian_pan"], row["id"]),
                )
                updated += 1

    conn.commit()
    if updated or orphans:
        logger.info(
            "Remapped G- client_uid to P- on %d rows; removed %d orphan G- master rows",
            updated,
            len(orphans) if _table_exists(conn, "client_master") else 0,
        )
    return updated


def apply_identity(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Attach client_uid / guardian_pan / pan_status to ETL row dicts."""
    from backend.etl.client_identity import attach_identity

    for i, row in enumerate(rows):
        attach_identity(row, seq=i)
    return rows


def init_schema(conn: sqlite3.Connection) -> None:
    """Apply the warehouse schema SQL (idempotent — uses CREATE IF NOT EXISTS)."""
    _migrate_broker_code_columns(conn)
    _migrate_etl_ingested_files(conn)
    _migrate_client_identity_columns(conn)
    sql = SCHEMA_FILE.read_text()
    conn.executescript(sql)
    _migrate_client_identity_columns(conn)
    backfill_client_identity(conn)
    scrub_invalid_broker_codes(conn)
    conn.commit()
    logger.info("Warehouse schema applied.")


def load_known_arns_by_registrar(conn: sqlite3.Connection) -> dict[str, set[str]]:
    """Return broker ARNs already present in the warehouse, grouped by registrar."""
    valid = sql_valid_broker_clause("broker_code")
    known: dict[str, set[str]] = {"CAMS": set(), "KFINTECH": set()}
    if not _table_exists(conn, "portfolios") and not _table_exists(conn, "transactions"):
        return known
    for table in ("portfolios", "transactions"):
        if not _table_exists(conn, table):
            continue
        rows = conn.execute(
            f"""
            SELECT DISTINCT registrar, broker_code
            FROM {table}
            WHERE {valid}
            """
        ).fetchall()
        for row in rows:
            reg = (row["registrar"] or "").upper()
            arn = normalize_broker_code(row["broker_code"])
            if arn and reg in known:
                known[reg].add(arn)
    return known


def load_ingested_keys(conn: sqlite3.Connection) -> set[tuple[str, str, str]]:
    """Return (registrar, file_path, checksum) tuples already ingested."""
    if not _table_exists(conn, "etl_ingested_files"):
        return set()
    rows = conn.execute(
        "SELECT registrar, file_path, checksum FROM etl_ingested_files"
    ).fetchall()
    return {(r[0], r[1], r[2]) for r in rows}


def record_ingested_file(
    conn: sqlite3.Connection,
    *,
    registrar: str,
    report_no: str,
    file_path: str,
    checksum: str,
    byte_size: int,
    from_date: str,
    to_date: str,
    sort_date: str,
    date_source: str,
    ingest_phase: str,
    etl_run_id: int,
    rows_affected: int,
) -> None:
    conn.execute(
        """INSERT OR IGNORE INTO etl_ingested_files
           (registrar, report_no, file_path, checksum, byte_size,
            from_date, to_date, sort_date, date_source, ingest_phase,
            etl_run_id, rows_affected)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            registrar, report_no, file_path, checksum, byte_size,
            from_date, to_date, sort_date, date_source, ingest_phase,
            etl_run_id, rows_affected,
        ),
    )
    conn.commit()


# ─── Upsert helpers ─────────────────────────────────────────────────────────

def upsert_scheme_master(conn: sqlite3.Connection, rows: list[dict[str, Any]]) -> int:
    sql = """
    INSERT INTO scheme_master
        (registrar, amc_code, amc_name, scheme_code, scheme_name, scheme_type, isin)
    VALUES
        (:registrar, :amc_code, :amc_name, :scheme_code, :scheme_name, :scheme_type, :isin)
    ON CONFLICT(registrar, scheme_code) DO UPDATE SET
        amc_name    = excluded.amc_name,
        scheme_name = excluded.scheme_name,
        scheme_type = excluded.scheme_type,
        isin        = excluded.isin,
        ingested_at = datetime('now')
    """
    return _executemany(conn, sql, rows)


def upsert_client_master(conn: sqlite3.Connection, rows: list[dict[str, Any]]) -> int:
    apply_identity(rows)
    sql = """
    INSERT INTO client_master
        (registrar, client_uid, pan, guardian_pan, pan_status,
         investor_name, email, mobile, address1, address2, address3,
         city, state, pincode, date_of_birth, tax_status, occupation,
         bank_name, bank_account, bank_ifsc, nominee_name, kyc_status)
    VALUES
        (:registrar, :client_uid, :pan, :guardian_pan, :pan_status,
         :investor_name, :email, :mobile, :address1, :address2, :address3,
         :city, :state, :pincode, :date_of_birth, :tax_status, :occupation,
         :bank_name, :bank_account, :bank_ifsc, :nominee_name, :kyc_status)
    ON CONFLICT(registrar, client_uid) DO UPDATE SET
        pan           = excluded.pan,
        guardian_pan  = excluded.guardian_pan,
        pan_status    = excluded.pan_status,
        investor_name = excluded.investor_name,
        email         = excluded.email,
        mobile        = excluded.mobile,
        address1      = excluded.address1,
        city          = excluded.city,
        state         = excluded.state,
        bank_name     = excluded.bank_name,
        bank_account  = excluded.bank_account,
        bank_ifsc     = excluded.bank_ifsc,
        ingested_at   = datetime('now')
    """
    return _executemany(conn, sql, rows)


def upsert_portfolios(conn: sqlite3.Connection, rows: list[dict[str, Any]]) -> int:
    apply_identity(rows)
    sql = """
    INSERT INTO portfolios
        (registrar, folio_no, client_uid, pan, guardian_pan, pan_status,
         investor_name, scheme_code, scheme_name, amc_code,
         broker_code, closing_units, current_value, nav, report_date, city,
         tax_status, holding_nature)
    VALUES
        (:registrar, :folio_no, :client_uid, :pan, :guardian_pan, :pan_status,
         :investor_name, :scheme_code, :scheme_name, :amc_code,
         :broker_code, :closing_units, :current_value, :nav, :report_date, :city,
         :tax_status, :holding_nature)
    ON CONFLICT(registrar, folio_no, scheme_code, report_date) DO UPDATE SET
        client_uid    = excluded.client_uid,
        guardian_pan  = excluded.guardian_pan,
        pan_status    = excluded.pan_status,
        closing_units = excluded.closing_units,
        current_value = excluded.current_value,
        nav           = excluded.nav,
        ingested_at   = datetime('now')
    """
    return _executemany(conn, sql, rows)


def upsert_aum_snapshots(conn: sqlite3.Connection, rows: list[dict[str, Any]]) -> int:
    apply_identity(rows)
    sql = """
    INSERT INTO aum_snapshots
        (registrar, snapshot_date, broker_code, folio_no, client_uid, pan, guardian_pan,
         investor_name, scheme_code, scheme_name, amc_code, units, nav, value, city)
    VALUES
        (:registrar, :snapshot_date, :broker_code, :folio_no, :client_uid, :pan, :guardian_pan,
         :investor_name, :scheme_code, :scheme_name, :amc_code, :units, :nav, :value, :city)
    ON CONFLICT(registrar, snapshot_date, folio_no, scheme_code) DO UPDATE SET
        client_uid   = excluded.client_uid,
        guardian_pan = excluded.guardian_pan,
        units        = excluded.units,
        nav          = excluded.nav,
        value        = excluded.value,
        ingested_at  = datetime('now')
    """
    return _executemany(conn, sql, rows)


def upsert_transactions(conn: sqlite3.Connection, rows: list[dict[str, Any]]) -> int:
    apply_identity(rows)
    sql = """
    INSERT INTO transactions
        (registrar, folio_no, client_uid, pan, guardian_pan, investor_name,
         scheme_code, scheme_name, amc_code,
         broker_code, trxn_type, trxn_type_raw, trade_date, post_date, units, nav,
         amount, trxn_no, remarks, stamp_duty, location)
    VALUES
        (:registrar, :folio_no, :client_uid, :pan, :guardian_pan, :investor_name,
         :scheme_code, :scheme_name, :amc_code,
         :broker_code, :trxn_type, :trxn_type_raw, :trade_date, :post_date, :units, :nav,
         :amount, :trxn_no, :remarks, :stamp_duty, :location)
    ON CONFLICT(registrar, trxn_no) DO NOTHING
    """
    return _executemany(conn, sql, rows)


def upsert_sip_register(conn: sqlite3.Connection, rows: list[dict[str, Any]]) -> int:
    apply_identity(rows)
    sql = """
    INSERT INTO sip_register
        (registrar, folio_no, client_uid, pan, guardian_pan, investor_name,
         scheme_code, scheme_name, sip_type,
         sip_amount, frequency, from_date, to_date, cease_date, reg_date, status, broker_code)
    VALUES
        (:registrar, :folio_no, :client_uid, :pan, :guardian_pan, :investor_name,
         :scheme_code, :scheme_name, :sip_type,
         :sip_amount, :frequency, :from_date, :to_date, :cease_date, :reg_date, :status, :broker_code)
    ON CONFLICT(registrar, folio_no, scheme_name, sip_type, from_date) DO UPDATE SET
        client_uid   = excluded.client_uid,
        guardian_pan = excluded.guardian_pan,
        status       = excluded.status,
        cease_date   = excluded.cease_date,
        broker_code  = excluded.broker_code,
        ingested_at  = datetime('now')
    """
    return _executemany(conn, sql, rows)


def insert_capital_gains(conn: sqlite3.Connection, rows: list[dict[str, Any]]) -> int:
    apply_identity(rows)
    sql = """
    INSERT OR IGNORE INTO capital_gains
        (registrar, folio_no, client_uid, pan, guardian_pan, investor_name,
         scheme_code, scheme_name, amc_code,
         broker_code, trade_date, units, purchase_nav, sale_nav, purchase_amount, sale_amount,
         gain_loss, gain_type, holding_days)
    VALUES
        (:registrar, :folio_no, :client_uid, :pan, :guardian_pan, :investor_name,
         :scheme_code, :scheme_name, :amc_code,
         :broker_code, :trade_date, :units, :purchase_nav, :sale_nav, :purchase_amount, :sale_amount,
         :gain_loss, :gain_type, :holding_days)
    """
    return _executemany(conn, sql, rows)


def start_etl_run(conn: sqlite3.Connection) -> int:
    """Log a new ETL run start and return the run_id."""
    cur = conn.execute(
        "INSERT INTO etl_runs (started_at, status) VALUES (?, 'running')",
        (datetime.now().isoformat(),),
    )
    conn.commit()
    return cur.lastrowid


def finish_etl_run(
    conn: sqlite3.Connection,
    run_id: int,
    status: str,
    files_processed: int,
    rows_inserted: int,
    error_message: str = "",
    details: str = "",
) -> None:
    conn.execute(
        """UPDATE etl_runs
           SET completed_at=?, status=?, files_processed=?, rows_inserted=?,
               error_message=?, details=?
           WHERE id=?""",
        (datetime.now().isoformat(), status, files_processed, rows_inserted,
         error_message, details, run_id),
    )
    conn.commit()


def scrub_invalid_broker_codes(conn: sqlite3.Connection) -> None:
    """Clear placeholder broker_code values (0, NOT PROVIDED) from the warehouse."""
    for table in ("portfolios", "aum_snapshots", "transactions", "sip_register", "capital_gains"):
        if not _table_exists(conn, table) or not _column_exists(conn, table, "broker_code"):
            continue
        conn.execute(
            f"""
            UPDATE {table}
            SET broker_code = NULL
            WHERE broker_code IS NOT NULL
              AND TRIM(broker_code) IN ('0', 'NOT PROVIDED')
            """,
        )
    conn.commit()
    logger.info("Scrubbed invalid broker_code placeholders from warehouse.")


def backfill_broker_codes(conn: sqlite3.Connection | None = None) -> None:
    """
    Propagate broker_code (ARN) across tables by folio.

    KFintech MFSD203 holdings often have AUM but empty Agent Code; MFSD211 / MFSD201
    carry the ARN on the same folio. Without this, ARN filters show transactions but
    zero AUM / client count.
    """
    own = conn is None
    if own:
        conn = get_connection()
    try:
        scrub_invalid_broker_codes(conn)
        valid_p2 = sql_valid_broker_clause("p2.broker_code")
        valid_p = sql_valid_broker_clause("p.broker_code")
        valid_t = sql_valid_broker_clause("t.broker_code")
        # holdings / snapshots ← another portfolio row on same folio (e.g. MFSD211)
        for table in ("portfolios", "aum_snapshots"):
            conn.execute(
                f"""
                UPDATE {table}
                SET broker_code = (
                    SELECT p2.broker_code FROM portfolios p2
                    WHERE p2.registrar = {table}.registrar
                      AND p2.folio_no = {table}.folio_no
                      AND {valid_p2}
                    LIMIT 1
                )
                WHERE broker_code IS NULL
                   OR TRIM(broker_code) = ''
                   OR TRIM(broker_code) IN ('0', 'NOT PROVIDED')
                """,
            )

        # holdings / snapshots ← latest transaction on folio
        for table in ("portfolios", "aum_snapshots"):
            conn.execute(
                f"""
                UPDATE {table}
                SET broker_code = (
                    SELECT t.broker_code FROM transactions t
                    WHERE t.registrar = {table}.registrar
                      AND t.folio_no = {table}.folio_no
                      AND {valid_t}
                    ORDER BY t.trade_date DESC
                    LIMIT 1
                )
                WHERE broker_code IS NULL
                   OR TRIM(broker_code) = ''
                   OR TRIM(broker_code) IN ('0', 'NOT PROVIDED')
                """,
            )

        conn.execute(
            f"""
            UPDATE sip_register
            SET broker_code = (
                SELECT p.broker_code FROM portfolios p
                WHERE p.registrar = sip_register.registrar
                  AND p.folio_no = sip_register.folio_no
                  AND {valid_p}
                LIMIT 1
            )
            WHERE broker_code IS NULL
               OR TRIM(broker_code) = ''
               OR TRIM(broker_code) IN ('0', 'NOT PROVIDED')
            """,
        )
        conn.execute(
            f"""
            UPDATE capital_gains
            SET broker_code = (
                SELECT p.broker_code FROM portfolios p
                WHERE p.registrar = capital_gains.registrar
                  AND p.folio_no = capital_gains.folio_no
                  AND {valid_p}
                LIMIT 1
            )
            WHERE broker_code IS NULL
               OR TRIM(broker_code) = ''
               OR TRIM(broker_code) IN ('0', 'NOT PROVIDED')
        """)
        conn.commit()
        logger.info("Broker code folio backfill complete.")
    finally:
        if own:
            conn.close()


# ─── Internal helper ────────────────────────────────────────────────────────

def _sanitize_broker_codes(rows: list[dict]) -> None:
    for row in rows:
        if "broker_code" in row:
            row["broker_code"] = normalize_broker_code(row.get("broker_code"))


def _executemany(conn: sqlite3.Connection, sql: str, rows: list[dict]) -> int:
    if not rows:
        return 0
    _sanitize_broker_codes(rows)
    try:
        cur = conn.executemany(sql, rows)
        conn.commit()
        return cur.rowcount
    except Exception as exc:
        logger.error("DB error: %s | first row: %s", exc, rows[0] if rows else {})
        conn.rollback()
        raise
