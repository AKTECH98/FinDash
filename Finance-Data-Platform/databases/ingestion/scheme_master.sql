-- Source reports: WBR39 (CAMS), KFintech Scheme Master CSV

CREATE TABLE IF NOT EXISTS amc (
    registrar TEXT NOT NULL,
    amc_code TEXT NOT NULL,
    amc_name TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (registrar, amc_code)
);

CREATE TABLE IF NOT EXISTS schemes (
    registrar TEXT NOT NULL,
    prod_code TEXT NOT NULL,
    amc_code TEXT NOT NULL,
    scheme_code TEXT NOT NULL,
    scheme_name TEXT NOT NULL,
    asset_class TEXT,
    isin_no TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (registrar, prod_code),
    FOREIGN KEY (registrar, amc_code) REFERENCES amc (registrar, amc_code)
);

CREATE INDEX IF NOT EXISTS idx_schemes_registrar_amc
    ON schemes (registrar, amc_code);
