# Warehouse database (`vibe` branch)

## Location

| Item | Path |
|------|------|
| Schema (committed) | [`database/warehouse_schema.sql`](../database/warehouse_schema.sql) |
| Runtime database | `data/warehouse.db` (gitignored) |
| Connection (API read) | [`backend/api/db.py`](../backend/api/db.py) → `get_db()` URI read-only |
| Connection (ETL / ETL status) | `get_rw_db()` read-write |

Schema is applied on ETL start via [`backend/etl/warehouse_db.py`](../backend/etl/warehouse_db.py) `init_schema()`, including migrations for older DBs missing `broker_code` on some tables.

## Tables

### `scheme_master`

AMC scheme reference (CAMS R39, etc.).

| Key | Columns |
|-----|---------|
| UNIQUE | `(registrar, scheme_code)` |

No `broker_code`.

### `client_master`

Investor demographics per registrar + PAN.

| Key | Columns |
|-----|---------|
| UNIQUE | `(registrar, pan)` |

No `broker_code`. ARN filtering uses portfolio `EXISTS` in API.

### `portfolios`

Holdings per folio, scheme, and report date.

| Important columns | `broker_code`, `current_value`, `closing_units`, `nav`, `report_date` |
| UNIQUE | `(registrar, folio_no, scheme_code, report_date)` |

**API “current” holdings:** row with `MAX(report_date)` per `(registrar, folio_no, scheme_code)` where `current_value` is set.

Index: `idx_portfolios_broker` on `broker_code`.

### `aum_snapshots`

Point-in-time AUM for growth charts (CAMS R22, KFintech MFSD203).

| UNIQUE | `(registrar, snapshot_date, folio_no, scheme_code)` |

Includes `broker_code`, `value`, `units`, `nav`.

### `transactions`

Transaction history (CAMS R2, KFintech MFSD201).

| UNIQUE | `(registrar, trxn_no)` |
| ETL upsert | `ON CONFLICT DO NOTHING` |

Includes `broker_code`, `trxn_type`, `trade_date`, `amount`, etc.

### `sip_register`

SIP / STP / SWP registrations (CAMS R49, KFintech MFSD243).

| UNIQUE | `(registrar, folio_no, scheme_name, sip_type, from_date)` |
| Status | `ACTIVE` or `CEASED` |

`broker_code` from parser or backfilled from portfolios after ETL.

### `capital_gains`

Realized gains (KFintech MFSD307 on `vibe`).

| Note | No UNIQUE on business keys — re-ETL may insert duplicates |
| Default registrar | `KFINTECH` |

Includes `broker_code`, `gain_type` (`STCG` / `LTCG`), `gain_loss`.

### `etl_runs`

ETL execution log for `/api/etl/status` and `/api/etl/history`.

| Columns | `started_at`, `completed_at`, `status`, `files_processed`, `rows_inserted`, `error_message`, `details` |
| Status values | `running`, `success`, `error` |

### `etl_ingested_files`

Per-file ingest ledger for incremental ETL (see [data-ingestion.md](data-ingestion.md)).

| Columns | `registrar`, `report_no`, `file_path`, `checksum`, `from_date`, `to_date`, `sort_date`, `date_source`, `ingest_phase`, `etl_run_id`, `rows_affected` |
| Unique | `(registrar, file_path, checksum)` |
| `ingest_phase` | `baseline`, `gap_fill`, `incremental`, `kft_other` |

## Indexes (broker / query performance)

- `transactions`: folio, pan, trade_date, registrar, **broker_code**
- `portfolios`: pan, registrar, **broker_code**
- `aum_snapshots`: snapshot_date, **broker_code**
- `capital_gains`: pan, **broker_code**
- `sip_register`: **broker_code**
- `client_master`: pan

## Upsert behavior (ETL)

Aligned with [data-ingestion.md](data-ingestion.md):

| Table | Conflict behavior |
|-------|-------------------|
| transactions | Ignore duplicate `trxn_no` |
| portfolios, aum_snapshots | Update measures |
| client_master, scheme_master, sip_register | Update fields |
| capital_gains | Insert only (`INSERT OR IGNORE` by row id — duplicates possible) |

## Multi-ARN data model

`broker_code` stores distributor ARN (e.g. `ARN-261854`). Populated from:

- CAMS: `BROKCODE` / `BROKER_COD` / `BROK_DLR_C` fields in parsers
- KFintech: column indices per report type (see data-ingestion doc)
- Backfill: SIP and capital gains from matching `portfolios.folio_no` when empty

## Related docs

- [data-ingestion.md](data-ingestion.md) — how rows are loaded
- [multi-arn.md](multi-arn.md) — how API filters by `broker_code`
- [api-reference.md](api-reference.md) — endpoints reading this DB
