-- ============================================================
-- Financial Dashboard Warehouse Schema
-- Unified CAMS + KFintech data warehouse
-- Applied once when warehouse.db is first created
-- ============================================================

PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

-- ============================================================
-- SCHEME MASTER
-- ============================================================
CREATE TABLE IF NOT EXISTS scheme_master (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    registrar       TEXT    NOT NULL,          -- 'CAMS' | 'KFINTECH'
    amc_code        TEXT,
    amc_name        TEXT,
    scheme_code     TEXT,
    scheme_name     TEXT    NOT NULL,
    scheme_type     TEXT,                      -- Equity, Debt, Hybrid, etc.
    isin            TEXT,
    ingested_at     TEXT    NOT NULL DEFAULT (datetime('now')),
    UNIQUE(registrar, scheme_code)
);

-- ============================================================
-- CLIENT MASTER
-- ============================================================
CREATE TABLE IF NOT EXISTS client_master (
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

-- ============================================================
-- PORTFOLIOS (Current Holdings per Folio/Scheme)
-- ============================================================
CREATE TABLE IF NOT EXISTS portfolios (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    registrar       TEXT    NOT NULL,
    folio_no        TEXT    NOT NULL,
    client_uid      TEXT,
    pan             TEXT,
    guardian_pan    TEXT,
    pan_status      TEXT    DEFAULT 'ok',
    investor_name   TEXT,
    scheme_code     TEXT,
    scheme_name     TEXT,
    amc_code        TEXT,
    broker_code     TEXT,
    closing_units   REAL,
    current_value   REAL,                      -- RUPEE_BAL / CLOSING_AS
    nav             REAL,
    report_date     TEXT,
    city            TEXT,
    tax_status      TEXT,
    holding_nature  TEXT,
    ingested_at     TEXT    NOT NULL DEFAULT (datetime('now')),
    UNIQUE(registrar, folio_no, scheme_code, report_date)
);

-- ============================================================
-- AUM SNAPSHOTS (Date-stamped for growth tracking)
-- ============================================================
CREATE TABLE IF NOT EXISTS aum_snapshots (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    registrar       TEXT    NOT NULL,
    snapshot_date   TEXT    NOT NULL,
    broker_code     TEXT,
    folio_no        TEXT,
    client_uid      TEXT,
    pan             TEXT,
    guardian_pan    TEXT,
    investor_name   TEXT,
    scheme_code     TEXT,
    scheme_name     TEXT,
    amc_code        TEXT,
    units           REAL,
    nav             REAL,
    value           REAL,
    city            TEXT,
    ingested_at     TEXT    NOT NULL DEFAULT (datetime('now')),
    UNIQUE(registrar, snapshot_date, folio_no, scheme_code)
);

-- ============================================================
-- TRANSACTIONS
-- ============================================================
CREATE TABLE IF NOT EXISTS transactions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    registrar       TEXT    NOT NULL,
    folio_no        TEXT,
    client_uid      TEXT,
    pan             TEXT,
    guardian_pan    TEXT,
    investor_name   TEXT,
    scheme_code     TEXT,
    scheme_name     TEXT,
    amc_code        TEXT,
    broker_code     TEXT,
    trxn_type       TEXT,                      -- Purchase, Redemption, SIP, Switch, etc.
    trxn_type_raw   TEXT,
    trade_date      TEXT,
    post_date       TEXT,
    units           REAL,
    nav             REAL,
    amount          REAL,
    trxn_no         TEXT,
    remarks         TEXT,
    stamp_duty      REAL    DEFAULT 0,
    location        TEXT,
    ingested_at     TEXT    NOT NULL DEFAULT (datetime('now')),
    UNIQUE(registrar, trxn_no)
);

-- ============================================================
-- SIP REGISTER
-- ============================================================
CREATE TABLE IF NOT EXISTS sip_register (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    registrar       TEXT    NOT NULL,
    folio_no        TEXT,
    client_uid      TEXT,
    pan             TEXT,
    guardian_pan    TEXT,
    investor_name   TEXT,
    scheme_code     TEXT,
    scheme_name     TEXT,
    sip_type        TEXT,                      -- SIP / STP / SWP
    sip_amount      REAL,
    frequency       TEXT,
    from_date       TEXT,
    to_date         TEXT,
    cease_date      TEXT,
    reg_date        TEXT,
    status          TEXT,                      -- 'ACTIVE' | 'CEASED'
    broker_code     TEXT,
    ingested_at     TEXT    NOT NULL DEFAULT (datetime('now')),
    UNIQUE(registrar, folio_no, scheme_name, sip_type, from_date)
);

-- ============================================================
-- CAPITAL GAINS (KFintech MFSD307)
-- ============================================================
CREATE TABLE IF NOT EXISTS capital_gains (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    registrar       TEXT    NOT NULL DEFAULT 'KFINTECH',
    folio_no        TEXT,
    client_uid      TEXT,
    pan             TEXT,
    guardian_pan    TEXT,
    investor_name   TEXT,
    scheme_code     TEXT,
    scheme_name     TEXT,
    amc_code        TEXT,
    broker_code     TEXT,
    trade_date      TEXT,
    units           REAL,
    purchase_nav    REAL,
    sale_nav        REAL,
    purchase_amount REAL,
    sale_amount     REAL,
    gain_loss       REAL,
    gain_type       TEXT,                      -- 'STCG' | 'LTCG'
    holding_days    INTEGER,
    ingested_at     TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- ============================================================
-- ETL RUNS LOG
-- ============================================================
CREATE TABLE IF NOT EXISTS etl_runs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at      TEXT    NOT NULL,
    completed_at    TEXT,
    status          TEXT    DEFAULT 'running',  -- 'running' | 'success' | 'error'
    files_processed INTEGER DEFAULT 0,
    rows_inserted   INTEGER DEFAULT 0,
    error_message   TEXT,
    details         TEXT
);

-- ============================================================
-- INGESTED FILE LEDGER (incremental ETL)
-- ============================================================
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

CREATE INDEX IF NOT EXISTS idx_etl_ingested_path ON etl_ingested_files(registrar, file_path);
CREATE INDEX IF NOT EXISTS idx_etl_ingested_run ON etl_ingested_files(etl_run_id);

-- ============================================================
-- INDEXES for common queries
-- ============================================================
CREATE INDEX IF NOT EXISTS idx_transactions_folio ON transactions(folio_no);
CREATE INDEX IF NOT EXISTS idx_transactions_pan ON transactions(pan);
CREATE INDEX IF NOT EXISTS idx_transactions_trade_date ON transactions(trade_date);
CREATE INDEX IF NOT EXISTS idx_transactions_registrar ON transactions(registrar);
CREATE INDEX IF NOT EXISTS idx_transactions_broker ON transactions(broker_code);
CREATE INDEX IF NOT EXISTS idx_portfolios_pan ON portfolios(pan);
CREATE INDEX IF NOT EXISTS idx_portfolios_registrar ON portfolios(registrar);
CREATE INDEX IF NOT EXISTS idx_portfolios_broker ON portfolios(broker_code);
CREATE INDEX IF NOT EXISTS idx_aum_snapshots_date ON aum_snapshots(snapshot_date);
CREATE INDEX IF NOT EXISTS idx_aum_snapshots_broker ON aum_snapshots(broker_code);
CREATE INDEX IF NOT EXISTS idx_capital_gains_pan ON capital_gains(pan);
CREATE INDEX IF NOT EXISTS idx_capital_gains_broker ON capital_gains(broker_code);
CREATE INDEX IF NOT EXISTS idx_client_master_pan ON client_master(pan);
CREATE INDEX IF NOT EXISTS idx_client_master_uid ON client_master(client_uid);
CREATE INDEX IF NOT EXISTS idx_portfolios_client_uid ON portfolios(client_uid);
CREATE INDEX IF NOT EXISTS idx_transactions_client_uid ON transactions(client_uid);
CREATE INDEX IF NOT EXISTS idx_sip_register_broker ON sip_register(broker_code);
