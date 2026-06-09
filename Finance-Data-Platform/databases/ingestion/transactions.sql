-- Source reports: WBR2 (CAMS), MFSD201 / MFSD307 (KFINTECH)

CREATE TABLE IF NOT EXISTS transactions (
    registrar TEXT NOT NULL,
    amc_code TEXT NOT NULL,
    folio_no TEXT NOT NULL,
    prod_code TEXT NOT NULL,
    trxn_no TEXT NOT NULL,
    units REAL NOT NULL, -- 4 decimal places
    trxn_type_code TEXT,
    trxn_mode TEXT,
    trxn_status TEXT,
    trade_date DATE,
    post_date DATE,
    pur_price REAL, -- 4 decimal places
    amount REAL, -- 4 decimal places
    broker_code TEXT,
    sub_broker_code TEXT,
    report_date DATE,
    trxn_nature TEXT,
    tax REAL, -- 4 decimal places
    total_tax REAL, -- 4 decimal places
    micr_no TEXT,
    remarks TEXT,
    reinvest_flag TEXT,
    stt REAL, -- 4 decimal places
    exit_load REAL, -- 4 decimal places
    trxn_type TEXT,
    trxn_charge REAL, -- 4 decimal places
    sip_trxn_no TEXT,
    euin TEXT,
    sys_regn_date DATE,
    acc_no TEXT,
    bank_name TEXT,
    gst_state_code TEXT,
    igst_amt REAL, -- 4 decimal places
    cgst_amt REAL, -- 4 decimal places
    sgst_amt REAL, -- 4 decimal places
    stamp_duty REAL, -- 4 decimal places
    last_source_message_id TEXT,
    last_report_date DATE,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (registrar, amc_code, folio_no, prod_code, trxn_no, units),
    FOREIGN KEY (registrar, prod_code) REFERENCES schemes (registrar, prod_code),
    FOREIGN KEY (registrar, folio_no, prod_code) REFERENCES folio_schemes (registrar, folio_no, prod_code)
);

CREATE INDEX IF NOT EXISTS idx_transactions_broker ON transactions (registrar, broker_code);
CREATE INDEX IF NOT EXISTS idx_transactions_trade_date ON transactions (registrar, trade_date);
