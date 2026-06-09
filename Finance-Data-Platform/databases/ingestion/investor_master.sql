-- Source reports: WBR9 (CAMS), MFSD211 / MFSD311 (KFINTECH)

CREATE TABLE IF NOT EXISTS investors (
    investor_uid TEXT NOT NULL PRIMARY KEY,
    investor_name TEXT,
    pan_no TEXT,
    guard_pan TEXT,
    inv_dob DATETIME,
    email TEXT,
    inv_mob_no TEXT,
    phone_office TEXT,
    phone_residence TEXT,
    inv_occupation TEXT,
    tax_status TEXT,
    address1 TEXT,
    address2 TEXT,
    address3 TEXT,
    city TEXT,
    pincode TEXT,
    last_report_date DATETIME,
    last_source_message_id TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS folios (
    registrar TEXT NOT NULL,
    folio_no TEXT NOT NULL,
    investor_uid TEXT NOT NULL,
    bank_name TEXT,
    bank_branch TEXT,
    account_type TEXT,
    account_no TEXT,
    bank_add1 TEXT,
    bank_add2 TEXT,
    bank_add3 TEXT,
    bank_city TEXT,
    bank_pincode TEXT,
    last_report_date DATETIME,
    last_source_message_id TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (registrar, folio_no),
    FOREIGN KEY (investor_uid) REFERENCES investors (investor_uid)
);

CREATE TABLE IF NOT EXISTS folio_schemes (
    registrar TEXT NOT NULL,
    folio_no TEXT NOT NULL,
    prod_code TEXT NOT NULL,
    broker_code TEXT,
    report_date DATETIME,
    last_source_message_id TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (registrar, folio_no, prod_code),
    FOREIGN KEY (registrar, folio_no) REFERENCES folios (registrar, folio_no),
    FOREIGN KEY (registrar, prod_code) REFERENCES schemes (registrar, prod_code)
);

CREATE TABLE IF NOT EXISTS joint_holders (
    registrar TEXT NOT NULL,
    folio_no TEXT NOT NULL,
    slot INTEGER NOT NULL,
    joint_holder_name TEXT,
    joint_pan TEXT,
    last_source_message_id TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (registrar, folio_no, slot),
    FOREIGN KEY (registrar, folio_no) REFERENCES folios (registrar, folio_no)
);

CREATE TABLE IF NOT EXISTS nominees (
    registrar TEXT NOT NULL,
    folio_no TEXT NOT NULL,
    slot INTEGER NOT NULL,
    nom_name TEXT,
    nom_relation TEXT,
    nom_addr1 TEXT,
    nom_addr2 TEXT,
    nom_addr3 TEXT,
    nom_city TEXT,
    nom_state TEXT,
    nom_pincode TEXT,
    nom_ph_off TEXT,
    nom_ph_res TEXT,
    nom_email TEXT,
    nom_percentage REAL, -- 2 decimal places
    last_source_message_id TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (registrar, folio_no, slot),
    FOREIGN KEY (registrar, folio_no) REFERENCES folios (registrar, folio_no)
);

CREATE TABLE IF NOT EXISTS investor_field_conflicts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    investor_uid TEXT NOT NULL,
    field_name TEXT NOT NULL,
    existing_value TEXT,
    incoming_value TEXT,
    existing_report_date DATETIME,
    incoming_report_date DATETIME,
    winner TEXT NOT NULL,
    broker_code TEXT,
    registrar TEXT,
    source_message_id TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (investor_uid) REFERENCES investors (investor_uid)
);

CREATE INDEX IF NOT EXISTS idx_folios_investor_uid ON folios (investor_uid);
CREATE INDEX IF NOT EXISTS idx_folio_schemes_broker ON folio_schemes (registrar, broker_code);
