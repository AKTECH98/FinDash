# Warehouse Ingestion

Unified SQLite warehouse at `data/ingestion/warehouse.db` with staged ingestion from CAMS and KFintech mailback reports.

Detailed mapping design (source of truth):

- [Column_Mapping-WBR39_Scheme_Master.md](Column_Mapping-WBR39_Scheme_Master.md) — scheme master
- [Column_Mapping-Investor_Master_Reports.md](Column_Mapping-Investor_Master_Reports.md) — investor master
- [Column_Mapping-Transactions.md](Column_Mapping-Transactions.md) — transactions
- [Column_Mapping-AUM_Reports.md](Column_Mapping-AUM_Reports.md) — AUM snapshots

## Package layout

```text
services/ingestion/
  __init__.py                 # public re-exports (run_ingestion, connect, OrchestratorConfig)
  config.py                   # paths, registrars, report-no tuples (incl. TRANSACTION_REPORTS, AUM_REPORTS, COVERAGE_REPORTS)
  utils/
    cleaning.py               # normalize_col_names, convert_to_string, remove_duplicates
    coerce.py                 # as_text, as_float, pick_col
    dates.py                  # parse_report_date, report_date_to_iso
  warehouse/
    connection.py             # connect, ensure_schema, utc_now_iso
    models.py                 # AmcRow, SchemeRow
    scheme_store.py           # replace_registrar_data
    investor_store.py
    transaction_store.py
    aum_store.py
    investor_uid.py
  loaders/
    io.py                     # read_dbf, read_csv, read_scheme_csv
    cams/                     # scheme_master, investor_master, transactions, aum
    kfintech/                 # scheme_master, investor_master, transactions, aum
  catalog/
    reports.py                # broker-filtered report selection from reports.db
  pipeline/
    config.py                 # OrchestratorConfig, RunSummary
    broker_state.py           # broker sync state, ingested_source_files checks
    stage1.py                 # scheme master load
    stage2.py                 # longest-duration broker onboarding
    stage3.py                 # incremental broker updates
    load_reports.py           # shared investor/transaction/aum load helpers
    orchestrator.py           # run_ingestion coordinator
  logging/
    run_logger.py
```

Scripts: `scripts/run_ingestion.py` (full staged run), `scripts/load_scheme_master.py` (alias for stage 1). Shared CLI args in `scripts/_cli.py`.

## Schema files

Applied in order by `services/ingestion/warehouse/connection.py`:

| SQL file | Source reports | Tables |
|----------|----------------|--------|
| `databases/ingestion/scheme_master.sql` | WBR39, KF Scheme Master CSV | `amc`, `schemes` |
| `databases/ingestion/investor_master.sql` | WBR9, MFSD211, MFSD311 | `investors`, `folios`, `folio_schemes`, `joint_holders`, `nominees`, `investor_field_conflicts` |
| `databases/ingestion/aum_snapshots.sql` | WBR22, MFSD203, MFSD310 | `aum_snapshots` |
| `databases/ingestion/transactions.sql` | WBR2, MFSD201, MFSD307 | `transactions` |
| `databases/ingestion/ingestion_meta.sql` | *(pipeline ops)* | `brokers`, `broker_sync_state`, `scheme_source_watermarks`, `ingested_source_files`, `ingestion_runs`, `ingestion_run_files`, `ingestion_run_events` |

**Column types** (SQLite stores ISO strings for dates; numerics as REAL):

| Table | Typed columns |
|-------|----------------|
| `aum_snapshots` | `report_date`, `last_report_date` → DATE; `bal_units`, `aum`, `nav` → REAL (4 dp) |
| `investors`, `folios`, `folio_schemes` | `inv_dob`, `last_report_date`, `report_date` → DATETIME; `nominees.nom_percentage` → REAL (2 dp) |
| `transactions` | `trade_date`, `post_date`, `report_date`, `sys_regn_date`, `last_report_date` → DATE; monetary/unit cols including `exit_load` → REAL (4 dp) |

Existing `warehouse.db` files are migrated in place on `ensure_schema` (column rename + value normalization via `PRAGMA user_version`). Optional one-off: `python scripts/migrate_warehouse_schema_types.py`.

Domain tables (report-sourced):

```mermaid
erDiagram
    amc ||--o{ schemes : "registrar, amc_code"
    investors ||--o{ folios : investor_uid
    investors ||--o{ investor_field_conflicts : audits
    folios ||--o{ folio_schemes : "registrar, folio_no"
    schemes ||--o{ folio_schemes : "registrar, prod_code"
    folios ||--o{ joint_holders : "registrar, folio_no"
    folios ||--o{ nominees : "registrar, folio_no"
    folio_schemes ||--o{ transactions : "registrar, folio_no, prod_code"
    folio_schemes ||--o{ aum_snapshots : "registrar, folio_no, prod_code"
    schemes ||--o{ transactions : "registrar, prod_code"
    schemes ||--o{ aum_snapshots : "registrar, prod_code"
```

Pipeline / ops tables (`ingestion_meta.sql`):

```mermaid
erDiagram
    brokers ||--o{ broker_sync_state : "registrar, broker_code"
    ingestion_runs ||--o{ ingestion_run_files : run_id
    ingestion_runs ||--o{ ingestion_run_events : run_id
```

`ingested_source_files` and `scheme_source_watermarks` are standalone (no FKs to domain tables).

## Stages

| Stage | Trigger | CAMS | KFintech |
|-------|---------|------|----------|
| 1 | Empty schemes or new WBR39 / scheme CSV | WBR39 | `data/KFinTech_Scheme_Master.csv` |
| 2 | New broker (no `stage2_completed_at`) | WBR9 + WBR2 per broker | MFSD211/311 + MFSD201 per broker |
| 3 | Broker onboarded + new reports | WBR9 + WBR2 + **WBR22** since watermark | MFSD311/211 + MFSD307 + **MFSD203/310** since watermark |

**Full (auto)** runs Stage 1 (when needed), then for each broker: Stage 2 if not yet onboarded, then Stage 3 in the **same run** once `stage2_completed_at` is set. Already-onboarded brokers run Stage 3 only.

**Selection logging:** when a file is picked for Stage 2 or 3, the run log includes `message_id`, date range, and filename, e.g. `Stage 2 selected investor WBR9 · msg-123 · 1990-01-01 → 2026-05-16 · report.dbf`.

**Stage 2 selection** (investor + transaction families):

- No ingested files yet for the broker/family: pick **one** longest-duration un-ingested file; skip others as `overlap_shorter_duration`.
- Ingested ledger exists: select **all** un-ingested files whose `to_date` extends past max ingested `to_date` for that family; skip the rest as `overlap_before_watermark`.

**Stage 3 cutoff** for each report family: `max(broker_sync_state watermark, max ingested to_date from ledger)`.

AUM reports are **Stage 3 only** (no Stage 2 longest-duration pick). Each snapshot date is retained historically in `aum_snapshots`.

Stage 2 and 3 always filter `report_metadata.broker_code` to the ARN being updated.

## Overlap skip logging (staged runs)

When stage 2 or 3 runs (Full auto, Single/Multiple stages 2/3, CLI staged runs), files that match a broker/report type but are **not selected** are logged as WARN events in `ingestion_run_events` and the run log file:

| Reason | When |
|--------|------|
| `overlap_shorter_duration` | Stage 2 — no ingested files yet; another un-ingested file had a longer date range |
| `overlap_before_watermark` | Stage 2 or 3 — candidate `to_date` is on or before max ingested ledger `to_date` or broker watermark |
| `overlap_missing_to_date` | Stage 2 or 3 — empty/unparseable `to_date` while a cutoff exists (investor/txn); AUM when neither `to_date` nor `mail_received_at` beats cutoff |

Custom file selection does not use overlap selection and does not emit these events.

## Duplicate file prevention

- `ingested_source_files` — one row per `message_id`; files already ingested are skipped
- `broker_sync_state` — per-broker date watermarks for incremental selection
- `scheme_source_watermarks` — Stage 1 WBR39 message_id / KF CSV hash

## Run ingestion

```bash
python scripts/run_ingestion.py \
  --warehouse-db data/ingestion/warehouse.db \
  --reports-db data/mailback_aws/reports.db \
  --downloads-root data/mailback_aws/downloads \
  [--broker ARN-358624] \
  [--registrar CAMS|KFINTECH] \
  [--stage 1|2|3]
```

Stage 1 only: `python scripts/load_scheme_master.py` or `python scripts/run_ingestion.py --stage 1`.

Logs: `data/ingestion/logs/run_{run_id}.log` plus `ingestion_runs`, `ingestion_run_files`, `ingestion_run_events` tables.

## Ingestion dashboard

Interactive Streamlit UI with a tabbed shell (Command Center, Run Ingestion, Run History, Broker Coverage) and a unified **Run Ingestion** modal: **Run Config** confirmation, then live progress in the same dialog. See **[ingestion_dashboard.md](ingestion_dashboard.md)** for launch instructions, tab guide, and architecture.

```bash
streamlit run apps/streamlit/warehouse_ingestion_dashboard/app.py
```

## Column mapping reference

Quick lookup for report column → warehouse table.column. Full detail, gap notes, and dropped-column appendices are in the linked mapping docs above.

### Scheme master (WBR39 / KF Scheme Master → `amc`, `schemes`)

| Report | Report column | DB table.column | Notes |
|--------|---------------|-----------------|-------|
| WBR39 | `amc_code` + `sch_code` | `schemes.prod_code` | CAMS: string concat |
| KF | `Product Code` | `schemes.prod_code` | |
| WBR39 / KF | `amc_code` / `AMC Code` | `amc.amc_code`, `schemes.amc_code` | |
| WBR39 / KF | `amc` / `AMC Name` | `amc.amc_name` | |
| WBR39 / KF | `sch_code` / `Scheme Code` | `schemes.scheme_code` | |
| WBR39 / KF | `sch_name` / `Scheme Description` + `Plan Description` | `schemes.scheme_name` | KF: join with space |
| WBR39 / KF | `asset_clas` / `Fund Type` | `schemes.asset_class` | nullable |
| WBR39 / KF | `isin_no` / `ISIN Number` | `schemes.isin_no` | nullable |

### Investor master (WBR9 / MFSD211 / MFSD311)

**`investors`**

| WBR9 | MFSD211/311 | DB column |
|------|-------------|-----------|
| `inv_name` | `investor_name` | `investor_name` |
| `pan_no` | `pan_number` | `pan_no` |
| `guard_pan` | `guardpanno` | `guard_pan` |
| `inv_dob` | `date_of_birth` | `inv_dob` |
| `email` | `email` | `email` |
| `mobile_no` | `mobile_number` | `inv_mob_no` |
| `phone_off` | `phone_office` | `phone_office` |
| `phone_res` | `phone_residence` | `phone_residence` |
| `occupation` | `occupation_description` | `inv_occupation` |
| `tax_status` | `statusdesc` | `tax_status` |
| `address1`–`address3` | `address_#1`–`address_#3` | `address1`–`address3` |
| `city` | `city` | `city` |
| `pincode` | `pincode` | `pincode` |
| — | — | `investor_uid` | derived: `I-{PAN}` or `G-{guard_pan}-norm(name)` |

**`folios`**

| WBR9 | MFSD211/311 | DB column |
|------|-------------|-----------|
| `foliochk` | `folio` | `folio_no` |
| `bank_name` | `bank_name` | `bank_name` |
| `branch` | `branch` | `bank_branch` |
| `ac_type` | `account_type` | `account_type` |
| `ac_no` | `bankaccno` | `account_no` |
| `b_address1`–`b_address3` | `bank_address_#1`–`#3` | `bank_add1`–`bank_add3` |
| `b_city` | `bank_city` | `bank_city` |
| `b_pincode` | — | `bank_pincode` | CAMS only |

**`folio_schemes`**

| WBR9 | MFSD211/311 | DB column | Notes |
|------|-------------|-----------|-------|
| `foliochk` | `folio` | `folio_no` | PK |
| `product` | `product_code` | `prod_code` | PK; join `schemes` |
| `broker_cod` | `broker_code` | `broker_code` | |
| `rep_date` | `report_date` | `report_date` | |
| `sch_name` | `fund_description` | — | join `schemes.scheme_name` instead |

**`joint_holders`** (PK: `registrar`, `folio_no`, `slot`)

| Slot | WBR9 | MFSD211/311 | DB columns |
|------|------|-------------|------------|
| 1 | `jnt_name1`, `joint1_pan` | `joint_name_1`, `pan2` | `joint_holder_name`, `joint_pan` |
| 2 | `jnt_name2`, `joint2_pan` | `joint_name_2`, `pan3` | `joint_holder_name`, `joint_pan` |

**`nominees`** (PK: `registrar`, `folio_no`, `slot`) — slot 1: `nom_name`/`nominee`, `relation`/`nominee_relation`, address/phone/email/ratio fields; slot 2: `nom2_*` / `nominee2_*` columns. See [investor mapping doc](Column_Mapping-Investor_Master_Reports.md) for full slot-2 column pairs.

### Transactions (WBR2 / MFSD201 / MFSD307 → `transactions`)

**Primary key:** `(registrar, amc_code, folio_no, prod_code, trxn_no, units)`

| WBR2 | MFSD201/307 | DB column | Notes |
|------|-------------|-----------|-------|
| `amc_code` | `fund` | `amc_code` | PK |
| `folio_no` | `folio_number` | `folio_no` | PK; FK → `folio_schemes` |
| `prodcode` | `product_code` | `prod_code` | PK; FK → `schemes` |
| `trxnno` | `transaction_number` | `trxn_no` | PK |
| `units` | `units` | `units` | PK; distinguishes reversal legs |
| `trxntype` | — | `trxn_type_code` | CAMS only |
| `trxnmode` | `transaction_mode` | `trxn_mode` | |
| `trxnstat` | `transaction_status` | `trxn_status` | |
| `traddate` | `transaction_date` | `trade_date` | |
| `postdate` | `process_date` | `post_date` | |
| `purprice` | `price` | `pur_price` | |
| `amount` | `amount` | `amount` | |
| `brokcode` | `agent_code` | `broker_code` | |
| `subbrok` | `sub_broker_code` | `sub_broker_code` | |
| `rep_date` | `report_date` | `report_date` | |
| `trxn_natur` | — | `trxn_nature` | CAMS only |
| `tax` | `tdsamount` | `tax` | |
| `total_tax` | — | `total_tax` | CAMS only |
| `micr_no` | — | `micr_no` | CAMS only |
| `remarks` | `remarks` | `remarks` | |
| `reinvest_f` | `dividend_option` | `reinvest_flag` | |
| `stt` | `stt` | `stt` | |
| `load` | `load_amount` | `exit_load` | REAL, 4 dp |
| `trxn_type_` + `trxn_suffi` | `transaction_description` + `transaction_type` | `trxn_type` | CAMS: concat; KF: join |
| `trxn_charg` | `trcharges` | `trxn_charge` | |
| `siptrxnno` | `sipregslno` | `sip_trxn_no` | |
| `euin` | `euin` | `euin` | |
| `sys_regn_d` | `sip_regn_date` | `sys_regn_date` | |
| `ac_no` | `bank_acno` | `acc_no` | |
| `bank_name` | `instrument_bank` | `bank_name` | |
| `gst_state_` | — | `gst_state_code` | CAMS only |
| `igst_amoun` | — | `igst_amt` | CAMS only |
| `cgst_amoun` | — | `cgst_amt` | CAMS only |
| `sgst_amoun` | — | `sgst_amt` | CAMS only |
| `stamp_duty` | `stamp_duty_charges` | `stamp_duty` | |

**Dropped (join instead):** `scheme`/`fund_description` → `schemes.scheme_name`; `inv_name`/`investor_name` → `folios` → `investors`; `tax_status`/`status` → `investors.tax_status`; `pan`/`pan1`/`guardpanno` → `investors` via folio.

### AUM snapshots (WBR22 / MFSD203 / MFSD310 → `aum_snapshots`)

**Primary key:** `(registrar, folio_no, prod_code, broker_code, report_date)` — historical; all snapshot dates retained.

| WBR22 | MFSD203/310 | DB column | Notes |
|-------|-------------|-----------|-------|
| `product` | `product_code` | `prod_code` | FK → `schemes` |
| `folio` | `folio_number` | `folio_no` | FK → `folio_schemes` |
| `brok_dlr_c` | `agent_code` | `broker_code` | part of PK |
| `units` | `balance` | `bal_units` | |
| `closing_as` | `aum` | `aum` | |
| `nav` | `nav` | `nav` | |
| `asset_date` / metadata | `report_date` | `report_date` | ISO as-of date |

**Dropped (join instead):** `scheme_nam`/`fund_description` → `schemes.scheme_name`; `inv_name`/`investor_name` → `folios` → `investors`.

Full detail: [Column_Mapping-AUM_Reports.md](Column_Mapping-AUM_Reports.md).

## Example queries

**Holdings for a broker:**

```sql
SELECT fs.folio_no, fs.prod_code, s.scheme_name, fs.broker_code
FROM folio_schemes fs
JOIN schemes s ON s.registrar = fs.registrar AND s.prod_code = fs.prod_code
WHERE fs.broker_code = 'ARN-358624';
```

**Investor for a folio:**

```sql
SELECT i.*
FROM folios f
JOIN investors i ON i.investor_uid = f.investor_uid
WHERE f.registrar = 'CAMS' AND f.folio_no = '12345678';
```

**Transactions with scheme and investor context:**

```sql
SELECT t.*, s.scheme_name, i.investor_name
FROM transactions t
JOIN schemes s ON s.registrar = t.registrar AND s.prod_code = t.prod_code
JOIN folios f ON f.registrar = t.registrar AND f.folio_no = t.folio_no
JOIN investors i ON i.investor_uid = f.investor_uid
WHERE t.broker_code = 'ARN-358624'
ORDER BY t.trade_date DESC
LIMIT 100;
```

**AUM history for a broker:**

```sql
SELECT a.report_date, a.bal_units, a.aum, a.nav, s.scheme_name, i.investor_name
FROM aum_snapshots a
JOIN schemes s ON s.registrar = a.registrar AND s.prod_code = a.prod_code
JOIN folios f ON f.registrar = a.registrar AND f.folio_no = a.folio_no
JOIN investors i ON i.investor_uid = f.investor_uid
WHERE a.broker_code = 'ARN-358624'
ORDER BY a.report_date DESC, a.prod_code;
```

## Upsert rules

- **Investors:** latest `report_date` wins; conflicts logged to `investor_field_conflicts`
- **Transactions:** upsert on `(registrar, amc_code, folio_no, prod_code, trxn_no, units)`; latest report wins
- **AUM snapshots:** upsert on `(registrar, folio_no, prod_code, broker_code, report_date)`; same date replaces metrics; different dates kept for history
- **FK violations:** skipped by default; use `--strict` to fail the run

## TODO — Upgrading the ingestion pipeline

Possible evolution paths, ordered by increasing effort. Items 1–2 and 4–5 remain open; item 3 is done.

1. **Explicit readiness gates (low effort)** — Add `schemes_ready(registrar)` and skip broker work when scheme masters are missing for that registrar. Rename `stage2_completed_at` → `onboarded_at` in docs/code when touching schema. Fixes the implicit stage 1 → 2 dependency without changing run behavior.

2. **Plan then execute (medium effort)** — Before running, query `warehouse.db` once and build a run plan (global stage 1 load/skip; per broker: stage 2, stage 3, or 2+3). Log the plan to `ingestion_runs.summary_json` and show it in the Streamlit **Run Config** modal. Execution walks the plan; operators see what Full (auto) will do before confirming a run.

3. ~~**Split Full (auto) stage 2 → 3 handoff (medium effort)**~~ — **Done.** Full (auto) runs stage 2 then stage 3 per broker in one run when needed (`_run_broker_stages` in `orchestrator.py`).

4. **Derive onboarding from ledger (higher effort)** — Drop `stage2_completed_at` and infer onboarding from `ingested_source_files` (no stage-2-family files → longest-duration selection; otherwise incremental). More accurate but heavier selection logic; partial onboarding failures are harder to represent than a single timestamp.

5. **Centralized run planner (higher effort; recommended long-term direction)** — Replace scattered orchestrator if/else with a single `resolve_ingestion_plan(conn, config) -> IngestionPlan` module that:
   - Computes global stage 1 load/skip from `schemes` + `scheme_source_watermarks`
   - Computes per-broker work (`onboard`, `incremental`, or skip) from scheme readiness, `broker_sync_state`, and `ingested_source_files`
   - Returns a structured plan for logging, Streamlit preview, and execution
   - Keeps numbered stages as UI/logging labels only; stage functions become thin executors

   **Why:** Combines the readiness and plan-preview wins from methods 1–2 without a full capability rewrite. One place to answer “what will this run do?” and to add future steps (e.g. reconciliations, validation passes).

   **Rollout:** Ship read-only plan preview first (`services/ingestion/pipeline/planner.py`), then wire `run_ingestion` to walk the plan.

## TODO — Dashboard and observability

- **Broker-wise update date range in run logs (TODO)** — Emit and surface, per ingestion run and per broker, the date range of report data that was actually loaded/updated (min/max `from_date`/`to_date` from files processed, or watermark before/after from `broker_sync_state`). Display in Streamlit Run History event log or a dedicated run summary table; mirror in `run_{run_id}.log` INFO lines for CLI parity. See [ingestion_dashboard.md](ingestion_dashboard.md#future-work).

## Tests

```bash
python -m unittest discover -s tests/test_warehouse_ingestion -p 'test_*.py'
```
