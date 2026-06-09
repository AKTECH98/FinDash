# AUM Mapping — WBR22, MFSD203, MFSD310

Cross-registrar column mapping and normalized table design for AUM (assets under management) snapshot ingestion.  
**Scope:** mapped snapshot columns only — not the full WBR22 DBF (15 columns) or MFSD203/310 CSV (~33 columns).

Related docs: [`Column_Mapping-WBR39_Scheme_Master.md`](Column_Mapping-WBR39_Scheme_Master.md), [`Column_Mapping-Investor_Master_Reports.md`](Column_Mapping-Investor_Master_Reports.md), [`Column_Mapping-Transactions.md`](Column_Mapping-Transactions.md).

---

## Reports covered

| Report | Registrar | Format | Notes |
|--------|-----------|--------|-------|
| **WBR22** | CAMS | DBF from mailback | Broker AUM snapshot as of report date |
| **MFSD203** | KFINTECH | CSV | AUM report |
| **MFSD310** | KFINTECH | CSV | AUM report (same layout as MFSD203) |

Column inventories: [`notebooks/col_22.csv`](../notebooks/col_22.csv) (WBR22), [`notebooks/col_203.csv`](../notebooks/col_203.csv), [`notebooks/col_310.csv`](../notebooks/col_310.csv).

Target database: `data/ingestion/warehouse.db` — `aum_snapshots` table alongside scheme, investor, and transaction tables.

Implementation: see [`warehouse_ingestion.md`](warehouse_ingestion.md).

---

## Source grain and unique keys

| Report | Source row grain | Verified (local data) |
|--------|------------------|------------------------|
| WBR22 | One row per `(folio, product)` per snapshot file | 0 duplicate `(folio, product)` pairs per file |
| MFSD203 / MFSD310 | One row per `(folio_number, product_code, report_date)` | 0 duplicates per file |

Each report file is a **point-in-time snapshot** — values (`bal_units`, `aum`, `nav`) are as of `report_date`.

### Warehouse primary key

**PK:** `(registrar, folio_no, prod_code, broker_code, report_date)`

| Canonical column | WBR22 source | KFintech source |
|------------------|--------------|-----------------|
| `registrar` | `CAMS` | `KFINTECH` |
| `folio_no` | `folio` | `folio_number` |
| `prod_code` | `product` | `product_code` |
| `broker_code` | `brok_dlr_c` | `agent_code` |
| `report_date` | `asset_date` (row) or metadata `to_date` | `report_date` |

### Upsert semantics (historical)

- **Different `report_date`** → separate rows retained (historical time series).
- **Same PK** (re-run of same snapshot) → update `bal_units`, `aum`, `nav`; do not delete other dates.
- **Not** investor-style latest-wins across dates.

### Foreign keys

```
schemes (registrar, prod_code)
    ← aum_snapshots (registrar, prod_code)

folio_schemes (registrar, folio_no, prod_code)
    ← aum_snapshots (registrar, folio_no, prod_code)

folios (registrar, folio_no) → investors
    ← join for investor_name (not stored on aum_snapshots)
```

---

## Stage rules

| Stage | AUM behavior |
|-------|----------------|
| 1 | Not applicable |
| 2 | **Not loaded** — no longest-duration AUM pick |
| 3 | Incremental only — new AUM reports since `aum_last_to_date` watermark (requires broker onboarded via stage 2 investor/transaction) |

Broker filter: `report_metadata.broker_code` must match the ARN being updated (same as other stage 3 reports).

---

## Redundancy analysis

Do **not** store on `aum_snapshots`; join master tables instead:

| Source column | Reason | Join to |
|---------------|--------|---------|
| `scheme_nam` / `fund_description` | Scheme name in Phase 1 | `schemes.scheme_name` via `(registrar, prod_code)` |
| `inv_name` / `investor_name` | Investor in Phase 2 | `folios` → `investors.investor_name` |

---

## Cross-registrar column mapping

| WBR22 | MFSD203 / MFSD310 | Description | Target column | Notes |
|-------|-------------------|-------------|---------------|-------|
| `product` | `product_code` | Scheme product code | `prod_code` | FK → `schemes` |
| `folio` | `folio_number` | Folio number | `folio_no` | FK → `folio_schemes` |
| `brok_dlr_c` | `agent_code` | Broker / ARN code | `broker_code` | part of PK |
| `units` | `balance` | Balance units | `bal_units` | |
| `closing_as` | `aum` | AUM value on report date | `aum` | |
| `nav` | `nav` | NAV on report date | `nav` | |
| `asset_date` | `report_date` | Snapshot as-of date | `report_date` | ISO date; see below |

### `report_date` derivation

| Registrar | Primary source | Fallback |
|-----------|----------------|----------|
| CAMS | Row `asset_date` (`DD-Mon-YYYY`, e.g. `19-May-2026`) | File metadata `to_date` from `report_metadata` |
| KFINTECH | CSV `report_date` column | — |

Metadata on load: `last_source_message_id`, `last_report_date` (DATE, normalized from source), `created_at`, `updated_at`.

---

## Normalized target table

### `aum_snapshots`

| Column | Notes |
|--------|-------|
| `registrar`, `folio_no`, `prod_code`, `broker_code`, `report_date` | PK |
| `bal_units`, `aum`, `nav` | nullable metrics (REAL, 4 dp) |
| `last_source_message_id`, `last_report_date` | provenance (`last_report_date` DATE) |
| `created_at`, `updated_at` | |

Schema: [`databases/ingestion/aum_snapshots.sql`](../databases/ingestion/aum_snapshots.sql).

---

## Dropped columns appendix

Columns present in source files but **not mapped**.

### WBR22 — not mapped (6 columns)

`city`, `ae_code`, `tax_status`, `inv_iin`, `folio_old`, `scheme_fol`

Plus identity/name columns intentionally dropped (join instead): `inv_name`, `scheme_nam`.

### MFSD203 / MFSD310 — not mapped

`fund`, `scheme_code`, `pledged`, `hold_mode`, `address_#1`–`address_#3`, `city`, `pincode`, `phone_residence`, `phone_office`, `fax`, `email`, `mobile_no`, `report_time`, `dividend_option`, `pldgbank`, `pan`, `plan`, `schemeisin`, `clientid`, `dpid`, `to_date`, `transaction_date`, `transaction_type` (310 only).

Plus: `fund_description`, `investor_name` — join master tables.

---

## Out of scope

- Stage 2 AUM onboarding
- Computing `aum` from `bal_units × nav` when source value is null
- Force re-ingest of already-ingested `message_id`s
