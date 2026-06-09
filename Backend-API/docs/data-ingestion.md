# Data ingestion (`vibe` branch)

ETL on **`vibe`** loads registrar extracts into `data/warehouse.db` using a **two-stage, per-ARN ingest plan** driven by mailback metadata in `data/mailback_aws/reports.db`. It does **not** download mailback emails (see [branches.md](branches.md)).

Entry point: [`backend/etl/run_etl.py`](../backend/etl/run_etl.py)

```bash
PYTHONPATH=. .venv/bin/python -m backend.etl.run_etl
PYTHONPATH=. .venv/bin/python -m backend.etl.run_etl --dry-run
PYTHONPATH=. .venv/bin/python -m backend.etl.run_etl --force
PYTHONPATH=. .venv/bin/python -m backend.etl.run_etl --registrar CAMS
```

Supporting modules: [`file_catalog.py`](../backend/etl/file_catalog.py), [`ingestion_plan.py`](../backend/etl/ingestion_plan.py), [`arn_sniff.py`](../backend/etl/arn_sniff.py), [`etl_config.py`](../backend/etl/etl_config.py).

## Input layout

Place (or sync) extracted registrar files here:

```
data/mailback_aws/
├── reports.db              # mailback metadata (from download pipeline)
└── downloads/
    ├── CAMS/extracted/      *.dbf
    └── KFINTECH/extracted/  *.csv
```

Paths (see [`etl_config.py`](../backend/etl/etl_config.py)):

- `REPORTS_DB` = `data/mailback_aws/reports.db` (override with env `REPORTS_DB_PATH`)
- `CAMS_DIR` / `KFINTECH_DIR` — extract folders
- `WAREHOUSE_DB` = `data/warehouse.db`

## Orchestration flow

1. `init_schema()` — warehouse DDL + `etl_ingested_files` ledger
2. Build **file catalog** from `reports.db` + disk fallback; **sniff `broker_code`** per file ([`arn_sniff.py`](../backend/etl/arn_sniff.py))
3. Load **known ARNs** per registrar from warehouse (`portfolios` / `transactions`)
4. **Ingestion plan** — per ARN + registrar: Stage 1 bootstrap or Stage 2 update; skip ledgered files (path + checksum)
5. Parse → upsert per file; record row in `etl_ingested_files` with phase `stage1_bootstrap` or `stage2_update`
6. Backfill `broker_code` on `sip_register` and `capital_gains` from `portfolios`
7. `finish_etl_run()` — status, counts, phase summary

Per-file errors are collected; other files still process. Overall `status=error` if any file failed.

### Two-stage model (per ARN + registrar)

An ARN is **known** when `broker_code` already appears in the warehouse for that registrar. Otherwise it is **bootstrap** (Stage 1).

| Stage | When | KFintech reports | CAMS reports | File selection |
|-------|------|------------------|--------------|----------------|
| **1 — bootstrap** | ARN not in warehouse for registrar | MFSD201, MFSD203, MFSD211, MFSD243 | WBR2, WBR9, WBR22, WBR49 | KFintech: **latest** `sort_date` per type; CAMS: **longest** `from_date`→`to_date` per type |
| **2 — update** | ARN already in warehouse (or bootstrap gate passed same run) | MFSD307, MFSD310, MFSD311, MFSD313 | WBR2, WBR9, WBR22, WBR49 | All pending files of those types, chronological |

**Bootstrap gate:** all four Stage-1 report types must exist in the catalog for that ARN. If any are missing, Stage 2 is skipped for that ARN+registrar (partial Stage 1 still runs).

**Run order:** all Stage-1 files across ARNs first (KFintech order `201 → 211 → 243 → 203`; CAMS order `9 → 2 → 22 → 49`), then Stage-2 files.

Stage routing uses **metadata `report_no` first** (e.g. `UM*` mailbacks tagged MFSD310 go to Stage 2 only; `UM*` tagged MFSD203 go to Stage 1). Ingest still uses parser detection in `run_etl.py`.

Many KFintech emails lack `from_date`/`to_date`; `sort_date` falls back to dispatch time, CSV `Report Date` scan, or filename.

## CAMS reports

Detection: [`backend/etl/parsers/cams_parser.py`](../backend/etl/parsers/cams_parser.py) `detect_cams_report_type()` (DBF field names).

| Type | Detection hint | Parser | Warehouse targets |
|------|----------------|--------|-------------------|
| R2 | `TRXNNO`, `TRADDATE` | `parse_r2_transactions` | `transactions` |
| R4 / R9 | `FOLIOCHK`, `CLOS_BAL` | `parse_portfolio` | `portfolios`, `client_master` |
| R22 | `BROK_DLR_C`, `CLOSING_AS` | `parse_r22_aum` | `aum_snapshots` |
| R39 | `AMC_CODE`, `SCH_CODE` | `parse_r39_scheme_master` | `scheme_master` |
| R49 | `AUT_TRNTYP`, `AUTO_AMOUN` | `parse_r49_sip` | `sip_register` |

**broker_code (CAMS):**

- R2 / portfolio: `BROKCODE` or `BROKER_COD` / `BROK_DLR_C`
- R49: no broker field in file → `broker_code` empty, then **post-ETL backfill** from portfolios

## KFintech reports

Detection: [`backend/etl/parsers/kfintech_parser.py`](../backend/etl/parsers/kfintech_parser.py) `detect_kfintech_report_type()` (filename prefix).

| Prefix | Parser | Warehouse targets |
|--------|--------|-------------------|
| MFSD201 | `parse_mfsd201_transactions` | `transactions` |
| MFSD203 | `parse_mfsd203_portfolio` | `portfolios`, `aum_snapshots`, `client_master` |
| MFSD211 / ST* | `parse_mfsd211_client_master` | `portfolios`, `client_master` |
| MFSD243 / MFSD313 | `parse_mfsd243_sip` | `sip_register` |
| MFSD307 | `parse_mfsd307_capital_gains` | `capital_gains` |
| MFSD310 | `parse_mfsd203_portfolio` (daily UM) | `portfolios`, `aum_snapshots`, `client_master` |
| MFSD311 | `parse_mfsd211_client_master` (daily ST) | `portfolios`, `client_master` |

### MFSD201 transaction columns

MFSD201 files include a **header row**. The parser maps by column name (`Transaction Number`, `Transaction Date`, `Agent Code`, `PAN1`, etc.). Legacy headerless rows use positional indices aligned to the current mailback layout (e.g. `Agent Code` at index 19).

`UM*` / `WBCUM*` files with `Balance` + `AUM` columns are treated as **MFSD203** portfolio snapshots, not transactions.

### broker_code column mapping (KFintech)

| Report | Field | Source column |
|--------|-------|----------------|
| MFSD201 transactions | broker_code | `Agent Code` |
| MFSD203 portfolio | Agent Code | `row[10]` |
| MFSD243 SIP | AgentCode | `vals[13]` |
| MFSD307 capital gains | AgentCode | `vals[19]` |
| MFSD211 client master | Broker Code | `vals[41]` |

Incorrect indices produce wrong or empty ARN data — re-run ETL after parser changes.

## Schema migration

[`warehouse_db.py`](../backend/etl/warehouse_db.py) `_migrate_broker_code_columns()`:

- `ALTER TABLE sip_register ADD COLUMN broker_code` if missing
- `ALTER TABLE capital_gains ADD COLUMN broker_code` if missing
- Creates broker indexes if not present

Needed when upgrading an older `warehouse.db` created before multi-ARN columns.

## Post-ETL backfill

After all files, SQL updates:

```sql
-- sip_register: folio → portfolios.broker_code
-- capital_gains: folio → portfolios.broker_code
```

Only rows where `broker_code` IS NULL or empty.

## Partial mailback sets

- Unknown filename / DBF layout → warning, skip file
- Missing folder → warning, skip registrar
- **Bootstrap:** missing any of the four Stage-1 report types for an ARN blocks Stage 2 for that ARN+registrar
- **Updates:** missing Stage-2 types (e.g. no MFSD307) only leaves related pages empty
- Files without a sniffed ARN are excluded from per-ARN plans (logged as warnings)

## Re-running ETL

Incremental runs process **only new or changed files** (checksum differs). Use `--force` to re-ingest everything. Ledger table: `etl_ingested_files` (see [database.md](database.md)).

| Table | On duplicate key |
|-------|------------------|
| transactions | Ignored (`ON CONFLICT(registrar, trxn_no) DO NOTHING`) |
| portfolios, aum_snapshots | Updated |
| client_master, scheme_master, sip_register | Updated |
| capital_gains | **May duplicate** — no business-key UNIQUE |

Stale holdings: if a folio disappears from a newer file, old `report_date` rows may remain until manual cleanup.

## ETL API and logging

| Endpoint | Purpose |
|----------|---------|
| `POST /api/etl/run` | Start subprocess |
| `GET /api/etl/status` | Latest `etl_runs` row |
| `GET /api/etl/history` | Last 10 runs |

Table definition: [database.md](database.md) → `etl_runs`.

## Running ETL

```bash
PYTHONPATH=. .venv/bin/python -m backend.etl.run_etl
```

Or **Refresh Data** in the dashboard sidebar.

## Related docs

- [database.md](database.md) — table definitions
- [multi-arn.md](multi-arn.md) — using `broker_code` in API/UI
- [api-reference.md](api-reference.md) — ETL endpoints
