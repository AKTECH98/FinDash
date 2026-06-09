# Data Schema & Cleaning Guide

Documentation for CAMS WBR report fields and cleaning rules used by the mailback pipeline when parsing extracted DBF files. Mailback metadata is stored in [`data/mailback_aws/reports.db`](../../data/mailback_aws/reports.db) — see [`docs/mailback_architecture.md`](../../docs/mailback_architecture.md).

**Scope:** Engine-agnostic column types and relationships. No SQL DDL. Five logical tables: `amc`, `scheme`, `investor`, `folio`, `transaction`.

---

## 1. Overview

### Source files (WBR reports)

| Report | DBF pattern (example) | Rows (sample run) | Role |
|--------|----------------------|-------------------|------|
| **WBR39** | `*R39.dbf` | ~7,098 | Scheme master — AMCs and schemes |
| **WBR9** | `*R9.dbf` | ~747 | Investor / folio snapshot — one row per (folio, scheme) |
| **WBR2** | `*R2.dbf` | ~7,993 | Transactions for a date range |

Loaded via `dbfread` from mailback extracts; cleaned and split into dimension + fact tables.

### Target tables

| Table | Built from | Purpose |
|-------|------------|---------|
| `amc` | WBR39 | Asset management companies |
| `scheme` | WBR39 | Mutual fund schemes |
| `investor` | WBR9 | Investor identity and contact |
| `folio` | WBR9 | Links folio → investor + AMC (no scheme) |
| `transaction` | WBR2 | Trades and corporate actions |

### Cross-report identifier map

Same business concept, different DBF column names:

| Concept | WBR39 | WBR9 | WBR2 (DBF) | Target column |
|---------|-------|------|------------|---------------|
| Scheme composite ID | `AMC_CODE` + `SCH_CODE` | `PRODUCT` | `PRODCODE` | `sch_id` |
| Scheme code (component) | `SCH_CODE` | — | — | `sch_code` |
| Folio | — | `FOLIOCHK` | `FOLIO_NO` | `folio` |
| Transaction ID | — | — | `AMC_CODE` + `TRXNNO` | `trxn_id` |

**Important:** WBR2 `PRODCODE` **is** `sch_id` (e.g. `K` + `03G` → `K03G`). Do **not** compute `sch_id = AMC_CODE + PRODCODE` — that double-counts the AMC prefix.

WBR9 `PRODUCT` equals WBR2 `PRODCODE` equals `scheme.sch_id`.

---

## Mailback `reports.db` (pipeline metadata)

SQLite at `data/mailback_aws/reports.db` ([`databases/mailback/schema.sql`](databases/mailback/schema.sql)). Not part of the CAMS warehouse tables below. Full design: [`docs/mailback_architecture.md`](docs/mailback_architecture.md).

### Normalization roadmap

| Phase | Status |
|-------|--------|
| Phase 1 normalization | Done |
| Phase 2 light | Done |
| Phase 2 Full (table split) | Done |
| Phase 3 Full (deprecate `reports` view, API/React) | TODO |

### Tables

| Table / view | Role |
|--------------|------|
| `messages` | Gmail `message_id`, verification fields, download lifecycle |
| `report_metadata` | CAMS/KFintech fields (`report_no`, dates, `broker_code`, …); `gmail_to` remains on `messages` for verification |
| `message_files` | File paths (`file_role`: `zip`, `extracted`, `download`) |
| `reports` | **VIEW** — wide compatibility shape for dashboard SQL |
| `pipeline_runs` / `run_messages` / `run_files` | Run junction tables (manifest sync + local pipeline; no S3 keys) |

---

## 3. Data cleaning

### 3.1 General (all dataframes)

- After `.str.strip()`, replace empty strings `""` with `pd.NA` on string columns so missing values do not become `"None"` in concatenated keys.
- Run `drop_duplicates()` on the full row (not only key columns) to catch exact duplicate lines.
- Before persist, print a validation summary per table: row count, null counts on critical columns, regex pass rates where applicable.
- Apply canonical renames once when building target frames (see [Column renames](#column-renames)).

#### Column renames

| Source | Rename to |
|--------|-----------|
| WBR9 `FOLIOCHK` | `folio` |
| WBR2 `FOLIO_NO` | `folio` |
| WBR2 `PRODCODE` | `sch_id` |

---

### 3.2 WBR39 — scheme master

**Drop from pipeline:** `FACE_VALUE` — remove from `wbr39_cols`, `SCHEME_TABLE`, and `scheme` table (not required for dashboard).

**Already in notebook:** strip whitespace; `AMC` → upper; `SCH_NAME` / `SF_NAME` → title case; parse `START_DATE`, `MATURE_DT` with `errors='coerce'`.

**Add:**

| Task | Detail |
|------|--------|
| SCH_NAME acronyms | After `.str.title()`, re-uppercase whitelist tokens (word boundaries): `SIP`, `ETF`, `NFO`, `IDCW`, `ELSS`, `GROWTH`, `DIRECT`, `REGULAR`, `FMP`, `STP`, `SWP`, `FOF`, `US`, `UK` |
| ISIN | Validate `^[A-Z]{2}[A-Z0-9]{9}[0-9]$`; log failures |
| MATURE_DT | ~309 / 7098 non-null after coerce — document sentinels (`1900-01-01`, blank) as null = open-ended scheme |
| Date sanity | Where both set: `START_DATE <= MATURE_DT` |
| Categories | Cast `SCH_TYPE`, `PLAN_TYPE`, `ASSET_CLAS`, `SEBI_CLASS` to categorical to surface typos |
| Codes | Uppercase `AMC_CODE`, `SCH_CODE`, `ISIN_NO`, `SF_CODE` |
| sch_id | `sch_id = AMC_CODE + SCH_CODE` on `SCHEME_TABLE`; unique on `(AMC_CODE, SCH_CODE)` |

---

### 3.3 WBR9 — investor / folio

**Already in notebook:** strip; title-case names, addresses, city; parse `REP_DATE`, `INV_DOB`.

**Add:**

| Task | Detail |
|------|--------|
| PAN / GUARD_PAN | Uppercase; regex `^[A-Z]{5}[0-9]{4}[A-Z]$`; invalid/blank guard → `pd.NA` |
| EMAIL | Lowercase; basic format check; null invalid |
| MOBILE_NO | Strip `+91`, spaces, dashes; require 10 digits |
| PINCODE | `^\d{6}$` |
| INV_DOB | Reject future dates; flag age outside 1–120 years |
| INV_NAME | Title Case via `display_name()` at ingest; `norm_name_key()` used only inside `inv_id` for guardian-PAN-only minors |

#### Investor key (`inv_id`)

**Rule:**

- **Has valid investor PAN:** `inv_id = P-{valid_pan_no}-G-{valid_guard_pan}`
- **Guardian PAN only (minor):** `inv_id = P--G-{valid_guard_pan}-N-{name_key}`
- **Neither valid PAN:** excluded (`no_valid_pan`)
- **Guardian PAN only but empty `name_key`:** excluded (`no_name_key`)

- Each PAN segment is uppercase matching `^[A-Z]{5}[0-9]{4}[A-Z]$`, or empty when absent/invalid.
- **`name_key`:** uppercase tokens from investor name (honorifics stripped, punctuation removed, tokens joined by `_`). Used only when investor PAN is missing.
- **`inv_name`:** Title Case display name stored separately; not part of the key when investor PAN is present.
- Examples: investor PAN only → `P-CHWPD1594D-G-`; guardian PAN only → `P--G-AUTPB9920B-N-KESHIA_BHAMBHANI`; both → `P-CHWPD1594D-G-ABCDE1234F`.
- **Folio tie-break:** One investor → many folios; one folio → exactly one investor (`folio` PK). Assign `folio.inv_id` from each WBR9 row; build `investor` from distinct `inv_id`.

**Folio table (WBR9):**

- One row per `folio` after `drop_duplicates('folio')` (WBR9 has one row per folio × scheme; scheme lives on transactions).
- `amc_code` from `PRODUCT` → `scheme` lookup (`PRODUCT` = `sch_id`).
- Do not store `sch_id` on `folio`.

---

### 3.4 WBR2 — transactions

**Already in notebook:** parse `TRADDATE`, `POSTDATE`; string cleanup on object columns.

**Add:**

| Task | Detail |
|------|--------|
| trxn_id | `trxn_id = AMC_CODE + str(TRXNNO)`; assert globally unique |
| sch_id | Rename `PRODCODE` → `sch_id` (do not concatenate with `AMC_CODE` again) |
| folio | Rename `FOLIO_NO` → `folio` |
| Dates | Parse `REP_DATE`, `SYS_REGN_D`; optional `trad_datetime` from `TRADDATE` + `TIME1` |
| Amounts | Explicit float on `PURPRICE`, `UNITS`, `AMOUNT`, `TAX`, `TOTAL_TAX`, `STT`, `LOAD`, `TRXN_CHARG`, `ELIGIB_AMT`, `IGST_AMOUN`, `CGST_AMOUN`, `SGST_AMOUN`, `STAMP_DUTY` |
| Categories | `TRXNTYPE`, `TRXNMODE`, `TRXNSTAT`, `TRXN_NATUR`, `SCHEME_TYP`, `TAX_STATUS` |
| Sanity | `POSTDATE >= TRADDATE`; for purchases, `AMOUNT ≈ UNITS * PURPRICE` within tolerance |
| Sign convention | Document whether redemptions are negative `AMOUNT` or always positive with `TRXNTYPE` |

**Columns to drop or ignore downstream (often null):** `ALTFOLIO`, `CA_INITIAT` (0–1 non-null in sample). `REVERSAL_C` sparse (~303 / 7993).

**Notebook fix (cell 23):** Replace incorrect `rename(columns={'PRODUCT': 'SCH_ID'})` — WBR2 has `PRODCODE`, not `PRODUCT`. Use `rename(columns={'PRODCODE': 'sch_id', 'FOLIO_NO': 'folio'})`.

**Optional sanity:** `transaction.sch_id.str.startswith(transaction.amc_code)` for rows where both are set.

---

## 4. Final schema (engine-agnostic)

Logical types: `text`, `integer`, `numeric`, `date`, `datetime`. `NOT NULL` / nullable as noted. PK = primary key, FK = foreign key.

---

### 4.1 `amc`

| Column | Type | Constraints | Source |
|--------|------|-------------|--------|
| `amc_code` | text | PK, NOT NULL | WBR39 `AMC_CODE` |
| `amc_name` | text | NOT NULL | WBR39 `AMC` |

---

### 4.2 `scheme`

| Column | Type | Constraints | Source |
|--------|------|-------------|--------|
| `sch_id` | text | PK, NOT NULL | `AMC_CODE + SCH_CODE` |
| `amc_code` | text | NOT NULL, FK → `amc.amc_code` | WBR39 |
| `sch_code` | text | NOT NULL | WBR39 `SCH_CODE` |
| `sch_name` | text | NOT NULL | WBR39 `SCH_NAME` |
| `sch_type` | text | nullable | WBR39 `SCH_TYPE` |
| `plan_type` | text | nullable | WBR39 `PLAN_TYPE` |
| `asset_class` | text | nullable | WBR39 `ASSET_CLAS` |
| `sebi_class` | text | nullable | WBR39 `SEBI_CLASS` |
| `parent_sch` | text | nullable | WBR39 `PARENT_SCH` |
| `isin_no` | text | nullable, indexed | WBR39 `ISIN_NO` |
| `sf_code` | text | nullable | WBR39 `SF_CODE` |
| `sf_name` | text | nullable | WBR39 `SF_NAME` |
| `start_date` | date | nullable | WBR39 `START_DATE` |
| `mature_date` | date | nullable | WBR39 `MATURE_DT` (null = open-ended) |

**Unique:** `(amc_code, sch_code)`

**Excluded:** `face_value` (dropped by design).

---

### 4.3 `investor`

| Column | Type | Constraints | Source |
|--------|------|-------------|--------|
| `inv_id` | text | PK, NOT NULL | `P-{pan}-G-{guard}` or `P--G-{guard}-N-{name_key}` for minors |
| `inv_name` | text | NOT NULL | WBR9 `INV_NAME` (display) |
| `pan_no` | text | NOT NULL, indexed | WBR9 `PAN_NO` |
| `guard_pan` | text | nullable | WBR9 `GUARD_PAN` |
| `guard_name` | text | nullable | WBR9 `GUARD_NAME` |
| `address1` | text | nullable | WBR9 |
| `address2` | text | nullable | WBR9 |
| `address3` | text | nullable | WBR9 |
| `city` | text | nullable | WBR9 `CITY` |
| `pincode` | text | nullable | WBR9 `PINCODE` |
| `email` | text | nullable | WBR9 `EMAIL` |
| `mobile_no` | text | nullable | WBR9 `MOBILE_NO` |
| `inv_dob` | date | nullable | WBR9 `INV_DOB` |
| `occupation` | text | nullable | WBR9 `OCCUPATION` |
| `tax_status` | text | nullable | WBR9 `TAX_STATUS` |
| `broker_cod` | text | nullable | WBR9 `BROKER_COD` (registration snapshot) |
| `txn_brokers` | text | nullable | Comma-separated distinct `brok_code` from WBR2 on this investor’s folios |
| `subbroker` | text | nullable | WBR9 `SUBBROKER` |
| `rep_date` | date | nullable | WBR9 `REP_DATE` (snapshot date) |

**Dedupe:** One row per `inv_id` after folio-first assignment.

---

### 4.4 `folio`

Link table only: which folio belongs to which investor and AMC. **No scheme column.**

| Column | Type | Constraints | Source |
|--------|------|-------------|--------|
| `folio` | text | PK, UNIQUE, NOT NULL | WBR9 `FOLIOCHK` / WBR2 `FOLIO_NO` |
| `inv_id` | text | NOT NULL, FK → `investor.inv_id` | Composite from WBR9 |
| `amc_code` | text | NOT NULL, FK → `amc.amc_code` | From WBR9 `PRODUCT` → `sch_id` → `amc_code` |

**Rules:**

- Many folios may share one `inv_id` (one investor, multiple folios).
- No two investors may share the same `folio`.
- Scheme-level holdings: join `transaction` on `folio` + `sch_id`.

---

### 4.5 `transaction`

#### Keys & foreign keys

| Column | Type | Constraints | Source (WBR2) |
|--------|------|-------------|---------------|
| `trxn_id` | text | PK, NOT NULL | `AMC_CODE + TRXNNO` |
| `trxn_no` | integer | NOT NULL | `TRXNNO` |
| `amc_code` | text | NOT NULL, FK → `amc` | `AMC_CODE` |
| `sch_id` | text | NOT NULL, FK → `scheme.sch_id` | `PRODCODE` → rename |
| `folio` | text | NOT NULL, FK → `folio.folio` | `FOLIO_NO` → rename |

#### Trade attributes

| Column | Type | Source |
|--------|------|--------|
| `scheme` | text | `SCHEME` (scheme name on txn) |
| `trxn_type` | text | `TRXNTYPE` |
| `trxn_mode` | text | `TRXNMODE` |
| `trxn_stat` | text | `TRXNSTAT` |
| `trxn_subtype` | text | `TRXNSUBTYP` |
| `trxn_nature` | text | `TRXN_NATUR` |
| `scheme_type` | text | `SCHEME_TYP` |
| `tax_status` | text | `TAX_STATUS` |
| `usercode` | text | `USERCODE` |
| `usrtrxno` | integer | `USRTRXNO` |
| `seq_no` | integer | `SEQ_NO` |
| `brok_code` | text | `BROKCODE` |
| `subbrok` | text | `SUBBROK` |
| `pan` | text | `PAN` |
| `inv_iin` | integer | `INV_IIN` |
| `location` | text | `LOCATION` |
| `ter_locati` | text | `TER_LOCATI` |
| `euin` | text | `EUIN` |
| `euin_valid` | text | `EUIN_VALID` |
| `euin_opted` | text | `EUIN_OPTED` |
| `scanrefno` | text | `SCANREFNO` |
| `amc_ref_no` | text | `AMC_REF_NO` |
| `original_t` | text | `ORIGINAL_T` |
| `dp_id` | text | `DP_ID` |
| `ac_no` | text | `AC_NO` |
| `bank_name` | text | `BANK_NAME` |
| `micr_no` | text | `MICR_NO` |
| `remarks` | text | `REMARKS` |
| `rev_remark` | text | `REV_REMARK` |
| `request_re` | text | `REQUEST_RE` |
| `transmissi` | text | `TRANSMISSI` |
| `applicatio` | text | `APPLICATIO` |
| `te_15h` | text | `TE_15H` |
| `swflag` | text | `SWFLAG` |
| `old_folio` | text | `OLD_FOLIO` |
| `folio_old` | text | `FOLIO_OLD` |
| `scheme_fol` | text | `SCHEME_FOL` |
| `reinvest_f` | text | `REINVEST_F` |
| `mult_brok` | text | `MULT_BROK` |
| `targ_src_s` | text | `TARG_SRC_S` |
| `trxn_type_` | text | `TRXN_TYPE_` |
| `ticob_trty` | text | `TICOB_TRTY` |
| `ticob_trno` | text | `TICOB_TRNO` |
| `ticob_post` | text | `TICOB_POST` |
| `src_of_txn` | text | `SRC_OF_TXN` |
| `trxn_suffi` | text | `TRXN_SUFFI` |
| `sub_brk_ar` | text | `SUB_BRK_AR` |
| `exch_dc_fl` | text | `EXCH_DC_FL` |
| `src_brk_co` | text | `SRC_BRK_CO` |
| `exchange_f` | text | `EXCHANGE_F` |
| `gst_state_` | text | `GST_STATE_` |

#### Amounts (numeric)

| Column | Source |
|--------|--------|
| `pur_price` | `PURPRICE` |
| `units` | `UNITS` |
| `amount` | `AMOUNT` |
| `brok_perc` | `BROKPERC` |
| `brok_comm` | `BROKCOMM` |
| `tax` | `TAX` |
| `total_tax` | `TOTAL_TAX` |
| `stt` | `STT` |
| `load` | `LOAD` |
| `trxn_charg` | `TRXN_CHARG` |
| `eligib_amt` | `ELIGIB_AMT` |
| `igst_amount` | `IGST_AMOUN` |
| `cgst_amount` | `CGST_AMOUN` |
| `sgst_amount` | `SGST_AMOUN` |
| `stamp_duty` | `STAMP_DUTY` |
| `reversal_c` | `REVERSAL_C` |
| `siptrxnno` | `SIPTRXNNO` |

#### Dates

| Column | Type | Source |
|--------|------|--------|
| `trad_date` | date | `TRADDATE` |
| `post_date` | date | `POSTDATE` |
| `rep_date` | date | `REP_DATE` |
| `sys_regn_d` | date | `SYS_REGN_D` |
| `trad_datetime` | datetime | `TRADDATE` + `TIME1` (derived) |

#### Omit from persisted schema (always or nearly null)

- `altfolio` (`ALTFOLIO`)
- `ca_initiat` (`CA_INITIAT`)

---

## 5. Entity-relationship diagram

```mermaid
erDiagram
  amc ||--o{ scheme : "amc_code"
  amc ||--o{ folio : "amc_code"
  investor ||--o{ folio : "inv_id"
  scheme ||--o{ transaction : "sch_id"
  folio ||--o{ transaction : "folio"
  amc ||--o{ transaction : "amc_code"

  amc {
    text amc_code PK
    text amc_name
  }
  scheme {
    text sch_id PK
    text amc_code FK
    text sch_code
    text sch_name
  }
  investor {
    text inv_id PK
    text inv_name
    text pan_no
  }
  folio {
    text folio PK
    text inv_id FK
    text amc_code FK
  }
  transaction {
    text trxn_id PK
    text sch_id FK
    text folio FK
    text amc_code FK
    integer trxn_no
  }
```

---

## 6. Orphan checks and dimension backfill

Run after building dimensions from WBR39/WBR9 and building `transaction` from WBR2.

### 6.1 Detection (anti-join)

| Check | Condition |
|-------|-----------|
| Missing AMC | `transaction.amc_code` ∉ `amc.amc_code` |
| Missing scheme | `transaction.sch_id` ∉ `scheme.sch_id` |
| Missing folio | `transaction.folio` ∉ `folio.folio` |

Example (pandas):

```python
orphan_amc = txn[~txn["amc_code"].isin(amc["amc_code"])]
orphan_scheme = txn[~txn["sch_id"].isin(scheme["sch_id"])]
orphan_folio = txn[~txn["folio"].isin(folio["folio"])]
```

### 6.2 Backfill rules

Insert distinct missing parents so every transaction row has valid FKs before load.

| Table | Insert from transaction | Notes |
|-------|-------------------------|--------|
| **amc** | Distinct orphan `amc_code` | `amc_name` = code if WBR39 has no row; flag for manual enrichment |
| **scheme** | Distinct orphan `sch_id` | `sch_id` = txn `sch_id` (was `PRODCODE`); `sch_code` = `sch_id[len(amc_code):]`; `sch_name` = `SCHEME`; `sch_type` = `SCHEME_TYP`; `amc_code` = `AMC_CODE`; WBR39-only fields nullable |
| **investor** | New `inv_id` when txn has valid identity | `P-{pan}-G-{guard}` or `P--G-{guard}-N-{name_key}` from txn; skip if excluded |
| **folio** | Distinct orphan `folio` | `amc_code`, `inv_id` from txn PAN identity |

**Universal dimensions:** `amc` and `scheme` are global CAMS master data (no broker column). Orphan backfill for AMC/scheme keys rows only by `amc_code` / `sch_id`; transaction `BROKCODE` does not create per-broker AMC or scheme rows.

**Order:** backfill `amc` → `scheme` → `investor` (if needed) → `folio`.

### 6.3 Validation output

Log before and after backfill:

- Count per orphan type
- Assert zero orphans post-backfill (or export remaining for review)
- Informational: count of `folio` rows with no matching `transaction` (idle folios)

---

## 7. Resolved decisions (summary)

| Topic | Decision |
|-------|----------|
| `FACE_VALUE` | Dropped from `scheme` |
| `folio` table | Only `folio`, `inv_id`, `amc_code` |
| `SCH_NAME` | Title-case + acronym whitelist |
| `inv_id` | `P-{pan}-G-{guard}` when investor PAN present; `P--G-{guard}-N-{name_key}` for guardian-PAN-only minors |
| `inv_name` | Title Case at ingest via `display_name()` |
| Folio uniqueness | One folio → one investor; one investor → many folios |
| WBR2 `FOLIO_NO` | Same as WBR9 `FOLIOCHK` → column `folio` |
| WBR2 `PRODCODE` | Is `sch_id`; rename on load; do not add `AMC_CODE` again |
| `trxn_id` | `AMC_CODE + TRXNNO` |
| Orphans | Detect and backfill into `amc`, `scheme`, `folio`, `investor` |
| Idle folios | WBR9 folios without WBR2 rows are OK |

---

## 8. Edge cases

| Scenario | Handling |
|----------|----------|
| Rows without valid investor or guardian PAN | Excluded to `investor_excluded` / `folio_excluded` (`no_valid_pan`); transactions for those folios are not loaded |
| Minor siblings (same guardian PAN, no investor PAN) | Distinct `inv_id` via `-N-{name_key}` suffix |
| Guardian PAN only but missing/blank name | Excluded (`no_name_key`) |
| Identical twins (same investor PAN and guard PAN) | Share one `inv_id` by design |
| Cross-registrar minor name typos (e.g. Oeshi vs Keshia) | Different `inv_id`; future fuzzy merge optional |
| AMC name missing on txn-only backfill | Use `amc_code` as placeholder `amc_name` until WBR39 refresh |
| `MATURE_DT` sentinels | Coerce invalid dates to null; treat null as open-ended |
| `sch_id` prefix check | Log rows where `sch_id` does not start with `amc_code` |

---

## 9. Reference: notebook → table mapping

| Notebook variable | Target table |
|-------------------|--------------|
| `AMC_TABLE` | `amc` |
| `SCHEME_TABLE` | `scheme` |
| `INVESTOR_TABLE` | `investor` |
| `FOLIO_TABLE` | `folio` |
| `TRANSACTION_TABLE` | `transaction` |

Related repo layout: mailback runtime metadata under `data/mailback_aws/`; **mailback pipeline SQLite** (`data/mailback_aws/reports.db`, schema [`databases/mailback/schema.sql`](../../databases/mailback/schema.sql)) stores one row per Gmail message via `messages`, `report_metadata`, `message_files`, and the **`reports` VIEW**. Column `broker_code` is parsed from extracted report files after local ZIP extract using the registry in [`services/mailback/storage/broker_code_registry.py`](../../services/mailback/storage/broker_code_registry.py); VIEW column `distributor_email` aliases `broker_code` for dashboard filtering. Audit coverage with [`scripts/audit_broker_columns.py`](../../scripts/audit_broker_columns.py). See [`docs/mailback_architecture.md`](../mailback_architecture.md).

### Mailback broker column map

Report type is detected from filename (`MFSD###`, `*R##.dbf`, subscription `UM`/`ST`/`WSREG` patterns) or `report_metadata.report_no`. Values must look like `ARN-*`. Registry: [`broker_code_registry.py`](../../services/mailback/storage/broker_code_registry.py).

| Report | Source column(s) | Normalized | Notes |
|--------|------------------|------------|-------|
| WBR2 | `BROKCODE` | `brokcode` | Transactions |
| WBR4 | `BROKCODE`, `BROKER_COD` | `brokcode`, `broker_cod` | Investor static |
| WBR9 | `BROKER_COD` | `broker_cod` | Investor snapshot |
| WBR22 | `BROK_DLR_C` | `brok_dlr_c` | |
| WBR39 | — | — | Scheme master; no broker |
| WBR49 | — | — | SIP registration DBF; no ARN in file |
| MFSD201, MFSD307 | `Agent Code` | `agent_code` | Transactions |
| MFSD203, MFSD310 | `Agent Code` | `agent_code` | AUM; ignore empty `Broker Code` |
| MFSD211, MFSD311 | `Broker Code`, `Agent Code` | `broker_code`, `agent_code` | Investor master |
| MFSD243, MFSD313 | `AgentCode` | `agentcode` | SIP registration CSV |

### Mailback date range map

When `from_date` / `to_date` are missing from email metadata, they are inferred from extracted files (COALESCE fill only). Output format: **DD/MM/YYYY**. Registry: [`report_date_registry.py`](../../services/mailback/storage/report_date_registry.py). Backfill: [`scripts/backfill_report_dates.py`](../../scripts/backfill_report_dates.py).

| Report | from_date source | to_date source | Notes |
|--------|-----------------|----------------|-------|
| WBR2 | `TRADDATE` min | `TRADDATE` max | Transaction window |
| WBR4, WBR9 | `REP_DATE` min | `REP_DATE` max | Snapshot |
| WBR22 | `ASSET_DATE` min | `ASSET_DATE` max | |
| WBR39, WBR49 | — | — | Skip |
| MFSD201, MFSD307 | `Transaction Date` / `Report Date` | same max | |
| MFSD203, MFSD310 | `Report Date` min | `To Date` max | AUM layout |
| MFSD211, MFSD311 | `Report Date` | `Report Date` | |
| MFSD243, MFSD313 | `Start Date` min | `End Date` max | SIP layout |

