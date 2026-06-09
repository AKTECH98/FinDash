-- Source reports: WBR22 (CAMS), MFSD203 / MFSD310 (KFINTECH)

CREATE TABLE IF NOT EXISTS aum_snapshots (
    registrar TEXT NOT NULL,
    folio_no TEXT NOT NULL,
    prod_code TEXT NOT NULL,
    broker_code TEXT NOT NULL,
    report_date DATE NOT NULL,
    bal_units REAL, -- 4 decimal places
    aum REAL, -- 4 decimal places
    nav REAL, -- 4 decimal places
    last_source_message_id TEXT,
    last_report_date DATE,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (registrar, folio_no, prod_code, broker_code, report_date),
    FOREIGN KEY (registrar, prod_code) REFERENCES schemes (registrar, prod_code),
    FOREIGN KEY (registrar, folio_no, prod_code) REFERENCES folio_schemes (registrar, folio_no, prod_code)
);

CREATE INDEX IF NOT EXISTS idx_aum_snapshots_broker_date
    ON aum_snapshots (registrar, broker_code, report_date);

CREATE INDEX IF NOT EXISTS idx_aum_snapshots_report_date
    ON aum_snapshots (registrar, report_date);
