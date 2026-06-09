-- Mailback SQLite schema (reports.db)
-- Phase 3: messages + report_metadata + message_files (canonical);
-- pipeline_runs + run_messages + run_files (run junctions, no S3 keys or manifest paths);
-- `reports` is a compatibility VIEW.

-- Pipeline run headers (Lambda + local sync); no manifest file paths or S3 URIs.
CREATE TABLE IF NOT EXISTS pipeline_runs (
    run_id TEXT PRIMARY KEY,
    source TEXT,
    started_at TEXT,
    finished_at TEXT,
    status TEXT,
    search_window TEXT,
    total_scanned INTEGER DEFAULT 0,
    total_downloaded INTEGER DEFAULT 0,
    total_skipped INTEGER DEFAULT 0,
    total_failed INTEGER DEFAULT 0,
    error_type TEXT,
    error_message TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

-- Per-run email outcomes (junction to messages); no duplicated Gmail profile fields.
CREATE TABLE IF NOT EXISTS run_messages (
    run_id TEXT NOT NULL,
    message_id TEXT NOT NULL,
    eligible INTEGER NOT NULL DEFAULT 0,
    reason TEXT,
    files_queued INTEGER NOT NULL DEFAULT 0,
    downloaded_new INTEGER NOT NULL DEFAULT 0,
    skipped_s3 INTEGER NOT NULL DEFAULT 0,
    failed INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (run_id, message_id),
    FOREIGN KEY (run_id) REFERENCES pipeline_runs(run_id),
    FOREIGN KEY (message_id) REFERENCES messages(message_id)
);

-- Per-run file outcomes (junction to messages); source_name + outcome only (no s3_key).
CREATE TABLE IF NOT EXISTS run_files (
    run_id TEXT NOT NULL,
    message_id TEXT NOT NULL,
    source_name TEXT NOT NULL,
    outcome TEXT NOT NULL,
    PRIMARY KEY (run_id, message_id, source_name),
    FOREIGN KEY (run_id) REFERENCES pipeline_runs(run_id),
    FOREIGN KEY (message_id) REFERENCES messages(message_id)
);

-- Canonical message identity + download lifecycle (Phase 2 Full).
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    message_id TEXT NOT NULL UNIQUE,
    subject TEXT,
    mail_received_at TEXT,
    gmail_message_id TEXT,
    gmail_thread_id TEXT,
    rfc822_message_id TEXT,
    gmail_sender TEXT,
    gmail_to TEXT,
    snippet TEXT,
    file_origin TEXT,
    download_status TEXT NOT NULL DEFAULT 'pending',
    download_error TEXT,
    download_attempts INTEGER NOT NULL DEFAULT 0,
    downloaded_at TEXT,
    deleted INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- CAMS/KFintech metadata (1:1 with messages). broker_code from extracted report files.
CREATE TABLE IF NOT EXISTS report_metadata (
    message_id TEXT PRIMARY KEY,
    download_url TEXT,
    file_size TEXT,
    request_status TEXT,
    from_date TEXT,
    to_date TEXT,
    funds TEXT,
    file_type TEXT,
    report_no TEXT,
    report_title TEXT,
    report_request_no TEXT,
    dispatch_date_time TEXT,
    broker_code TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (message_id) REFERENCES messages(message_id)
);

-- Operational file paths (1:N per message).
CREATE TABLE IF NOT EXISTS message_files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    message_id TEXT NOT NULL,
    filename TEXT NOT NULL,
    local_path TEXT NOT NULL,
    file_role TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(message_id, filename),
    FOREIGN KEY (message_id) REFERENCES messages(message_id)
);

CREATE INDEX IF NOT EXISTS idx_pipeline_runs_source
    ON pipeline_runs(source);
CREATE INDEX IF NOT EXISTS idx_run_messages_run_id
    ON run_messages(run_id);
CREATE INDEX IF NOT EXISTS idx_run_messages_message_id
    ON run_messages(message_id);
CREATE INDEX IF NOT EXISTS idx_run_files_run_id
    ON run_files(run_id);
CREATE INDEX IF NOT EXISTS idx_run_files_message_id
    ON run_files(message_id);
CREATE INDEX IF NOT EXISTS idx_messages_deleted_status
    ON messages(deleted, download_status);
CREATE INDEX IF NOT EXISTS idx_messages_file_origin
    ON messages(file_origin);
CREATE INDEX IF NOT EXISTS idx_messages_mail_received_at
    ON messages(mail_received_at);
CREATE INDEX IF NOT EXISTS idx_messages_gmail_to
    ON messages(gmail_to);
CREATE INDEX IF NOT EXISTS idx_message_files_message_id
    ON message_files(message_id);
CREATE INDEX IF NOT EXISTS idx_message_files_local_path
    ON message_files(local_path);
CREATE INDEX IF NOT EXISTS idx_report_metadata_broker_code
    ON report_metadata(broker_code);

-- Backward-compatible wide row shape for dashboard queries (read-only).
CREATE VIEW IF NOT EXISTS reports AS
SELECT
    m.id,
    m.message_id,
    m.subject,
    rm.broker_code AS distributor_email,
    rm.broker_code,
    rm.download_url,
    rm.file_size,
    rm.request_status,
    rm.from_date,
    rm.to_date,
    rm.funds,
    rm.file_type,
    rm.report_no,
    rm.report_title,
    rm.report_request_no,
    rm.dispatch_date_time,
    m.file_origin,
    m.download_status,
    m.download_error,
    m.download_attempts,
    m.downloaded_at,
    (SELECT mf.local_path FROM message_files mf
     WHERE mf.message_id = m.message_id AND mf.file_role = 'zip'
     LIMIT 1) AS zip_path,
    (SELECT GROUP_CONCAT(mf.local_path, ',')
     FROM message_files mf
     WHERE mf.message_id = m.message_id AND mf.file_role = 'extracted'
     ORDER BY mf.filename) AS extracted_path,
    (SELECT GROUP_CONCAT(mf.local_path, ',')
     FROM message_files mf
     WHERE mf.message_id = m.message_id
     ORDER BY mf.file_role, mf.filename) AS downloaded_paths,
    m.mail_received_at,
    m.gmail_message_id,
    m.gmail_thread_id,
    m.rfc822_message_id,
    m.gmail_sender,
    m.gmail_to,
    m.snippet,
    m.deleted,
    m.created_at,
    m.updated_at
FROM messages m
LEFT JOIN report_metadata rm ON rm.message_id = m.message_id;

-- Local-only file rows for Email Preview (reports view + message_files).
CREATE VIEW IF NOT EXISTS v_local_email_files AS
SELECT
    r.message_id,
    r.subject,
    r.mail_received_at,
    r.distributor_email,
    r.gmail_sender,
    r.gmail_to,
    r.file_origin,
    r.download_status,
    r.deleted,
    r.report_no,
    mf.filename,
    mf.local_path AS file_local_path,
    CASE WHEN mf.file_role = 'extracted' THEN mf.local_path ELSE NULL END AS file_extracted_path,
    r.download_status AS file_download_status
FROM reports r
JOIN message_files mf ON mf.message_id = r.message_id
WHERE r.deleted = 0
  AND mf.local_path IS NOT NULL
  AND mf.local_path != '';

-- Per-run email detail (join run junction to canonical tables).
CREATE VIEW IF NOT EXISTS v_run_message_detail AS
SELECT
    rm.run_id,
    rm.message_id,
    rm.eligible,
    rm.reason,
    rm.files_queued,
    rm.downloaded_new,
    rm.skipped_s3,
    rm.failed,
    m.subject,
    m.mail_received_at,
    m.gmail_sender,
    m.gmail_to,
    m.file_origin,
    m.download_status,
    meta.broker_code AS distributor_email,
    meta.broker_code,
    meta.report_no
FROM run_messages rm
JOIN messages m ON m.message_id = rm.message_id
LEFT JOIN report_metadata meta ON meta.message_id = rm.message_id;
