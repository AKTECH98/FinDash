-- Pipeline operations tables (not sourced from registrar reports)

CREATE TABLE IF NOT EXISTS brokers (
    registrar TEXT NOT NULL,
    broker_code TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (registrar, broker_code)
);

CREATE TABLE IF NOT EXISTS broker_sync_state (
    registrar TEXT NOT NULL,
    broker_code TEXT NOT NULL,
    stage2_completed_at TEXT,
    investor_last_to_date TEXT,
    transaction_last_to_date TEXT,
    investor_last_message_id TEXT,
    transaction_last_message_id TEXT,
    aum_last_to_date TEXT,
    aum_last_message_id TEXT,
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (registrar, broker_code),
    FOREIGN KEY (registrar, broker_code) REFERENCES brokers (registrar, broker_code)
);

CREATE TABLE IF NOT EXISTS scheme_source_watermarks (
    registrar TEXT NOT NULL,
    source_kind TEXT NOT NULL,
    source_message_id TEXT,
    source_path_hash TEXT,
    loaded_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (registrar, source_kind)
);

CREATE TABLE IF NOT EXISTS ingested_source_files (
    message_id TEXT NOT NULL PRIMARY KEY,
    registrar TEXT NOT NULL,
    broker_code TEXT,
    report_no TEXT NOT NULL,
    stage INTEGER NOT NULL,
    run_id TEXT NOT NULL,
    local_path TEXT,
    from_date TEXT,
    to_date TEXT,
    ingested_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_ingested_source_files_broker
    ON ingested_source_files (registrar, broker_code, report_no);

CREATE TABLE IF NOT EXISTS ingestion_runs (
    run_id TEXT NOT NULL PRIMARY KEY,
    stage INTEGER,
    status TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    trigger_mode TEXT NOT NULL DEFAULT 'auto',
    summary_json TEXT
);

CREATE TABLE IF NOT EXISTS ingestion_run_files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    message_id TEXT NOT NULL,
    report_no TEXT NOT NULL,
    broker_code TEXT,
    registrar TEXT NOT NULL,
    local_path TEXT,
    from_date TEXT,
    to_date TEXT,
    rows_read INTEGER NOT NULL DEFAULT 0,
    rows_inserted INTEGER NOT NULL DEFAULT 0,
    rows_updated INTEGER NOT NULL DEFAULT 0,
    rows_skipped INTEGER NOT NULL DEFAULT 0,
    errors INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (run_id) REFERENCES ingestion_runs (run_id)
);

CREATE TABLE IF NOT EXISTS ingestion_run_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    level TEXT NOT NULL,
    message TEXT NOT NULL,
    context_json TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (run_id) REFERENCES ingestion_runs (run_id)
);

CREATE INDEX IF NOT EXISTS idx_ingestion_run_events_run_id
    ON ingestion_run_events (run_id);
