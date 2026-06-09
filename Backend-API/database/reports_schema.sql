CREATE TABLE sqlite_sequence(name,seq);
CREATE TABLE mailback_runs (
    run_id TEXT PRIMARY KEY,
    source TEXT,
    started_at TEXT,
    finished_at TEXT,
    status TEXT,
    total_scanned INTEGER DEFAULT 0,
    total_downloaded INTEGER DEFAULT 0,
    total_skipped INTEGER DEFAULT 0,
    total_failed INTEGER DEFAULT 0,
    error_type TEXT,
    error_message TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE mailback_emails (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT,
    message_id TEXT,
    sender TEXT,
    subject TEXT,
    received_at TEXT,
    registrar TEXT,
    classification TEXT,
    status TEXT,
    skip_reason TEXT,
    error_message TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP, gmail_message_id TEXT, gmail_thread_id TEXT, rfc822_message_id TEXT, snippet TEXT,
    UNIQUE(run_id, message_id)
);
CREATE TABLE mailback_files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT,
    message_id TEXT,
    filename TEXT,
    s3_key TEXT,
    local_path TEXT,
    extracted_path TEXT,
    checksum TEXT,
    file_type TEXT,
    download_status TEXT,
    extract_status TEXT,
    error_message TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(run_id, message_id, filename)
);
CREATE INDEX idx_mailback_emails_message ON mailback_emails(message_id);
CREATE INDEX idx_mailback_files_message ON mailback_files(message_id);
CREATE TABLE messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    message_id TEXT NOT NULL UNIQUE,
    subject TEXT,
    mail_received_at TEXT,
    gmail_message_id TEXT,
    gmail_thread_id TEXT,
    rfc822_message_id TEXT,
    gmail_sender TEXT,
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
CREATE TABLE report_metadata (
    message_id TEXT PRIMARY KEY,
    distributor_email TEXT,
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
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (message_id) REFERENCES messages(message_id)
);
CREATE TABLE message_files (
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
CREATE INDEX idx_messages_deleted_status
    ON messages(deleted, download_status);
CREATE INDEX idx_messages_file_origin
    ON messages(file_origin);
CREATE INDEX idx_messages_mail_received_at
    ON messages(mail_received_at);
CREATE INDEX idx_message_files_message_id
    ON message_files(message_id);
CREATE INDEX idx_message_files_local_path
    ON message_files(local_path);
CREATE VIEW reports AS
SELECT
    m.id,
    m.message_id,
    m.subject,
    rm.distributor_email,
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
    m.snippet,
    m.deleted,
    m.created_at,
    m.updated_at
FROM messages m
LEFT JOIN report_metadata rm ON rm.message_id = m.message_id
/* reports(id,message_id,subject,distributor_email,download_url,file_size,request_status,from_date,to_date,funds,file_type,report_no,report_title,report_request_no,dispatch_date_time,file_origin,download_status,download_error,download_attempts,downloaded_at,zip_path,extracted_path,downloaded_paths,mail_received_at,gmail_message_id,gmail_thread_id,rfc822_message_id,gmail_sender,snippet,deleted,created_at,updated_at) */;
CREATE VIEW v_local_email_files AS
SELECT
    r.message_id,
    r.subject,
    r.mail_received_at,
    r.distributor_email,
    r.gmail_sender,
    r.file_origin,
    r.download_status,
    r.deleted,
    r.report_no,
    mf.filename,
    mf.local_path AS file_local_path,
    CASE WHEN mf.file_role = 'extracted' THEN mf.local_path ELSE NULL END AS file_extracted_path,
    NULL AS s3_key,
    r.download_status AS file_download_status
FROM reports r
JOIN message_files mf ON mf.message_id = r.message_id
WHERE r.deleted = 0
  AND mf.local_path IS NOT NULL
  AND mf.local_path != ''
/* v_local_email_files(message_id,subject,mail_received_at,distributor_email,gmail_sender,file_origin,download_status,deleted,report_no,filename,file_local_path,file_extracted_path,s3_key,file_download_status) */;
