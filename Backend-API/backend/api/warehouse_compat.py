"""
warehouse_compat.py — TEMP VIEW layer mapping ingestion warehouse schema
to the legacy table/column names expected by dashboard API routers.
"""

import sqlite3

# Temp views created per connection (see init_compat_views).

_TRXN_TYPE_CASE = """
CASE
    WHEN COALESCE(t.trxn_nature, t.trxn_type, '') LIKE '%Redemption%'
      OR COALESCE(t.trxn_nature, t.trxn_type, '') LIKE '%Switchout%'
      OR COALESCE(t.trxn_nature, t.trxn_type, '') LIKE '%Switch Out%'
    THEN 'Redemption'
    WHEN COALESCE(t.trxn_nature, t.trxn_type, '') LIKE '%Systematic%'
      OR COALESCE(t.trxn_nature, t.trxn_type, '') LIKE '%SIP%'
    THEN 'SIP'
    WHEN COALESCE(t.trxn_nature, t.trxn_type, '') LIKE '%Purchase%'
      OR COALESCE(t.trxn_nature, t.trxn_type, '') LIKE '%Switch-In%'
      OR COALESCE(t.trxn_nature, t.trxn_type, '') LIKE '%Switch In%'
      OR COALESCE(t.trxn_nature, t.trxn_type, '') LIKE '%NFO%'
    THEN 'Purchase'
    ELSE COALESCE(t.trxn_type, t.trxn_type_code, 'Other')
END
"""

_PORTFOLIO_SELECT = """
SELECT
    NULL AS id,
    a.registrar,
    a.folio_no,
    i.pan_no AS pan,
    i.investor_name,
    s.scheme_code,
    s.scheme_name,
    s.amc_code,
    a.broker_code,
    a.bal_units AS closing_units,
    a.aum AS current_value,
    a.nav,
    a.report_date,
    i.city,
    i.tax_status,
    NULL AS holding_nature,
    a.created_at AS ingested_at,
    f.investor_uid AS client_uid,
    i.guard_pan AS guardian_pan,
    'ok' AS pan_status
FROM main.aum_snapshots a
JOIN main.schemes s
    ON s.registrar = a.registrar AND s.prod_code = a.prod_code
JOIN main.folios f
    ON f.registrar = a.registrar AND f.folio_no = a.folio_no
JOIN main.investors i
    ON i.investor_uid = f.investor_uid
"""


def init_compat_views(conn: sqlite3.Connection) -> None:
    """Create session-scoped views that shadow ingestion tables with legacy names."""
    conn.executescript(f"""
CREATE TEMP VIEW portfolios AS
{_PORTFOLIO_SELECT};

CREATE TEMP VIEW client_master AS
SELECT DISTINCT
    NULL AS id,
    f.registrar,
    i.investor_uid AS client_uid,
    i.pan_no AS pan,
    i.guard_pan AS guardian_pan,
    'ok' AS pan_status,
    i.investor_name,
    i.email,
    i.inv_mob_no AS mobile,
    i.address1,
    i.address2,
    i.address3,
    i.city,
    NULL AS state,
    i.pincode,
    i.inv_dob AS date_of_birth,
    i.tax_status,
    i.inv_occupation AS occupation,
    f.bank_name,
    f.account_no AS bank_account,
    NULL AS bank_ifsc,
    NULL AS nominee_name,
    NULL AS kyc_status,
    i.created_at AS ingested_at
FROM main.investors i
JOIN main.folios f ON f.investor_uid = i.investor_uid;

CREATE TEMP VIEW scheme_master AS
SELECT
    NULL AS id,
    s.registrar,
    s.amc_code,
    a.amc_name,
    s.scheme_code,
    s.scheme_name,
    s.asset_class AS scheme_type,
    s.isin_no AS isin,
    s.created_at AS ingested_at
FROM main.schemes s
LEFT JOIN main.amc a
    ON a.registrar = s.registrar AND a.amc_code = s.amc_code;

CREATE TEMP VIEW transactions AS
SELECT
    t.registrar || ':' || t.trxn_no AS id,
    t.registrar,
    t.folio_no,
    i.pan_no AS pan,
    i.investor_name,
    s.scheme_code,
    s.scheme_name,
    t.amc_code,
    t.broker_code,
    {_TRXN_TYPE_CASE} AS trxn_type,
    COALESCE(t.trxn_type, t.trxn_type_code) AS trxn_type_raw,
    t.trade_date,
    t.post_date,
    t.units,
    t.pur_price AS nav,
    t.amount,
    t.trxn_no,
    t.remarks,
    COALESCE(t.stamp_duty, 0) AS stamp_duty,
    NULL AS location,
    t.created_at AS ingested_at,
    f.investor_uid AS client_uid,
    i.guard_pan AS guardian_pan
FROM main.transactions t
JOIN main.schemes s
    ON s.registrar = t.registrar AND s.prod_code = t.prod_code
JOIN main.folios f
    ON f.registrar = t.registrar AND f.folio_no = t.folio_no
JOIN main.investors i
    ON i.investor_uid = f.investor_uid;

CREATE TEMP VIEW aum_snapshots AS
SELECT
    NULL AS id,
    a.registrar,
    a.report_date AS snapshot_date,
    a.broker_code,
    a.folio_no,
    i.investor_name,
    i.pan_no AS pan,
    s.scheme_code,
    s.scheme_name,
    s.amc_code,
    a.bal_units AS units,
    a.nav,
    a.aum AS value,
    i.city,
    a.created_at AS ingested_at,
    f.investor_uid AS client_uid,
    i.guard_pan AS guardian_pan
FROM main.aum_snapshots a
JOIN main.schemes s
    ON s.registrar = a.registrar AND s.prod_code = a.prod_code
JOIN main.folios f
    ON f.registrar = a.registrar AND f.folio_no = a.folio_no
JOIN main.investors i
    ON i.investor_uid = f.investor_uid;
""")
