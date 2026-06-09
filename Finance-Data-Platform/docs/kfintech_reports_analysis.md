# KFintech Reports Analysis

**Date:** 2026-05-31  
**Sources:** [DistributorManual.pdf](DistributorManual.pdf) (v2.1, Dec 2025), local mailback extracts under `data/mailback_aws/downloads/KFINTECH/`, metadata in `data/mailback_aws/reports.db`.

This document describes KFintech distributor mailback/subscription reports, how they appear in this project, and **KFintech-native identifier rules** derived from profiling CSV samples.

**Out of scope:** SIP/STP report deep-dive (listed for completeness only).

---

## 1. Executive summary

- KFintech delivers mutual-fund distributor data via **mfs.kfintech.com** mailback (on-demand) and **subscription** emails (`distributorcare@kfintech.com`), similar in *business role* to CAMS WBR mailback but with **different file formats, field names, fund codes, and primary keys**.
- In this repo, KFintech files are **CSV with long header names**; CAMS mailback uses **DBF with short names** (WBR39, WBR9, WBR2).
- Core non-SIP report families in your downloads:
  - **Transactions:** MFSD201 (mailback), MFSD307 (subscription) — identical 90-column layout.
  - **Investor master:** MFSD211 (mailback), MFSD311 (subscription) — identical 129-column layout.
  - **Client AUM:** MFSD203 (mailback), MFSD310 (subscription) — identical 37-column layout.
- **Primary transaction key:** `Transaction ID` (long composite string). `NewUnqno` is always `Transaction ID` + `"0"`. `Transaction Number` alone is **not** globally unique across overlapping mailback files.
- **Product / scheme key:** `Product Code` = `Fund` + `Scheme Code` (verified 100% on pooled samples). Numeric `Fund` (e.g. `125`) is **not** equivalent to CAMS single-letter `AMC_CODE`.
- **Investor master grain:** one row per **folio × product** per file snapshot; `Investor ID` and `CommonAccNo` are empty in all profiled rows.

---

## 2. Data store boundary

Two persistence layers exist in this project:

| Store | Path | Purpose | KFintech? |
|-------|------|---------|-----------|
| Mailback pipeline | `data/mailback_aws/reports.db` | Gmail message metadata, download status, `report_no`, dates | Yes (`file_origin = KFINTECH`) |
| Raw / extracted files | `data/mailback_aws/downloads/KFINTECH/extracted/` | ZIP extracts (CSV) | Yes |

**Explicit non-goals:**

- No unified investor/folio across CAMS and KFintech by PAN or folio string.
- No reuse of CAMS `sch_id`, `trxn_id`, or `inv_id` formulas without KFintech-specific validation (see §4 and Appendix A).

---

## 3. Reports in your environment

### 3.1 Mailback metadata (`reports.db`)

KFintech rows with a known `report_no` (as of profiling):

| Report | Emails | From date (min) | To date (max) | File type |
|--------|--------|-----------------|---------------|-----------|
| MFSD307 | 10 | 19/05/2026 | 31/05/2026 | CSV |
| MFSD310 | 9 | 19/05/2026 | 31/05/2026 | CSV |
| MFSD311 | 6 | 19/05/2026 | 31/05/2026 | CSV |
| MFSD201 | 4 | 01/01/1992 | 30/05/2026 | CSV |
| MFSD211 | 2 | 01/01/1993 | 30/05/2026 | CSV |
| MFSD243 | 2 | 01/01/1993 | 30/05/2026 | CSV — **SIP (deferred)** |

Six additional KFintech messages have empty `report_no` in metadata (likely need HTML/metadata backfill).

### 3.2 Extracted files (`KFINTECH/extracted/`)

**Non-SIP files analyzed (31 files):**

| Category | Pattern / report | Files | Total rows (sum of files) | Columns |
|----------|------------------|-------|---------------------------|---------|
| Transactions | `MFSD201_*`, `MFSD307_*` | 4 + 9 = 13 | 137 (pooled; 35 unique txn IDs) | 90 |
| Investor master | `MFSD211_*`, `*ST879201677.csv` | 2 + 6 = 8 | 88 (30 unique folios) | 129 |
| Client AUM | `MFSD203_*`, `*UM2804182067.csv` | 2 + 10 = 12 | 52 | 37 |

**SIP files present but not analyzed (5 files):** `MFSD243_*`, `MFSD313_*` (`WSREG` in filename).

### 3.3 Filename conventions

| Pattern | Example | Report role |
|---------|---------|---------------|
| `MFSD###_WBTRN{ref}_{id}.csv` | `MFSD201_WBTRN28209477_374999.csv` | Transaction (MFSD201 / MFSD307) |
| `MFSD###_WBMST{ref}_{id}.csv` | `MFSD211_WBMST8791996_405450.csv` | Investor master (MFSD211 / MFSD311) |
| `MFSD###_WBCUM{ref}_{id}.csv` | `MFSD203_WBCUM12614352_400962_0.csv` | Client-wise AUM (MFSD203 / MFSD310) |
| `{ts}ST{ref}.csv` | `0546208488766ST879201677.csv` | Subscription investor master (MFSD311 layout; no `MFSD` prefix) |
| `{ts}UM{ref}.csv` | `0150018398766UM2804182067.csv` | Subscription AUM (MFSD310 layout) |
| `MFSD###_WSREG*` | `MFSD313_WSREG7773683_681747.csv` | **SIP — deferred** |

`ST` / `UM` suffixes align with subscription request refs in email subjects (e.g. `WBMST8792016`, `WBTRN28041807`).

### 3.4 Delivery channels (manual)

| Channel | Manual section | Behavior |
|---------|----------------|----------|
| **Subscription** | §1.1 | Scheduled reports to registered email (MFSD301+, e.g. MFSD307/310/311) |
| **Mailback** | §1.2 | On-demand reports from portal (MFSD201+ procurement, brokerage, analytical, general, special) |

MFSD201 and MFSD307 are both named “Transaction Report”; MFSD211 and MFSD311 are both “Investor Master Information”. Same CSV schemas within each pair; different scheduling and typical date ranges in your mailbox.

---

## 4. KFintech identifier rules (empirical)

Profiling pooled **137 transaction rows** (13 files) and **88 investor-master rows** (8 files), excluding SIP.

### 4.1 Product / scheme

| Rule | Result |
|------|--------|
| `Product Code` = `Fund` + `Scheme Code` | **100%** (137/137 rows) |
| Example | `Fund=125`, `Scheme Code=SCGP` → `Product Code=125SCGP` |
| Distinct products in sample | 7 codes across 3 funds: `125`, `127`, `172` |

**Implication:** Use `Product Code` as the natural scheme/product identifier (`kfin_product_code`). Derive `fund_code` and `scheme_code` by splitting only if lengths are validated per fund family.

**Not CAMS:** CAMS `sch_id` uses letter `AMC_CODE` (e.g. `K`) + `SCH_CODE`. KFintech uses numeric fund house codes (`125` = Groww MF in samples).

### 4.2 Transaction identity

| Column | Non-null | Unique (pooled) | Notes |
|--------|----------|-----------------|-------|
| `Transaction Number` | 137 | 35 | Repeats across files |
| `Transaction ID` | 137 | 35 | Same cardinality as `Transaction Number` |
| `NewUnqno` | 137 | 35 | **Always** `Transaction ID` + `"0"` |
| `Ihno` | 137 | 35 | Internal ref; pairs with `Application Number` |
| `Application Number` | 136 | 34 | One null in pool |

**Within a single CSV file:** `Transaction ID` is unique (each file’s row count equals unique txn IDs).

**Across files:** 34 of 35 transaction IDs appear in more than one file (overlapping mailback/subscription deliveries). **136 of 137 rows** are duplicates when keyed only on `Transaction ID` — deduplication is required on ingest.

**MFSD201 vs MFSD307:** 34 unique IDs in MFSD201, 17 in MFSD307, **16 overlap** (same transactions in both channels).

**Example row:**

```
Transaction ID:     SC51021442041NEW275646
Transaction Number: 275646
Folio Number:       51021442041
Product Code:       125SCGP
Application Number: SCGPG20068427
Ihno:               20068427
```

`Transaction ID` embeds product/scheme prefix, folio, txn subtype (`NEW`), and transaction number — **not** `Fund + Transaction Number`.

| Proposed key | Use |
|--------------|-----|
| **Primary:** `transaction_id` ← CSV `Transaction ID` | Stable logical transaction |
| **Surrogate (optional):** `new_unqno` | Redundant; derivable |
| **Reject for global PK:** `transaction_number` alone | Collides across folios/products and duplicates across files |
| **Reject CAMS-style:** `fund_code + transaction_number` | Only 35 unique for 137 rows; wrong semantics |

### 4.3 Folio

| Source | Column | Unique (pooled) |
|--------|--------|-----------------|
| Transactions | `Folio Number` | 30 |
| Investor master | `Folio` | 30 |

Folio values align between reports (30 folios in both pools). Join **transaction → investor master** on **`Folio` + `Product Code`** succeeds for all txn rows in sample (430 row-multiple matches due to repeated snapshot rows in investor files).

**Grain:** Folio is **not** unique in investor master — multiple rows per folio (one per **product** / scheme). Max one PAN per folio in sample.

### 4.4 Investor identity

| Column | Populated in sample? | Notes |
|--------|----------------------|-------|
| `PAN Number` | Yes | 12 unique PANs for 30 folios |
| `Investor Name` | Yes | |
| `Investor ID` | **No** (0 non-null) | Do not use as key |
| `CommonAccNo` | **No** (0 non-null) | Do not use as key |

**Derived key (usable):** `upper(normalize_whitespace(PAN)) + '|' + upper(normalize_whitespace(Investor Name))` → 12 unique values, 30 folios, **0 folios with multiple derived IDs**.

Alternative: treat **folio** as the investor-facing account key at registrar level; attach PAN/name as attributes.

**Not CAMS:** CAMS `inv_id` from WBR9 is `PAN + normalized name` at build time. Same formula may work on KFintech **if** PAN is always present; validate on full history.

### 4.5 AUM snapshots (MFSD203 / MFSD310)

- 37 columns; includes `Folio Number`, `Product Code`, `Balance`, `AUM`, `NAV`, `Report Date`, `To Date`.
- **Not** equivalent to WBR9 `CLOS_BAL` / WBR39; separate fact table if ingested (`kfin_aum_snapshot`).
- Pooled 52 rows from 12 files; multiple snapshots per folio/product across files.

### 4.6 Deduplication policy (recommended)

When processing multiple overlapping mailback drops:

1. Deduplicate transactions on **`transaction_id`** (keep latest by `Report Date` + `Report Time` or source file mtime).
2. Treat investor master as snapshots keyed by **`folio` + `product_code` + `report_date`**.
3. Track source file path + SHA-256 per registrar for audit.

---

## 5. Proposed KFintech-native logical tables

Logical model only — **no DDL in this task**.

```mermaid
erDiagram
  kfin_fund ||--o{ kfin_product : lists
  kfin_product ||--o{ kfin_folio_position : held_on
  kfin_folio ||--o{ kfin_folio_position : has
  kfin_investor ||--o{ kfin_folio : owns
  kfin_folio ||--o{ kfin_transaction : posts
  kfin_product ||--o{ kfin_transaction : trades
  kfin_folio_position ||--o{ kfin_aum_snapshot : values
```

| Table | Grain | Primary key | Main source reports |
|-------|-------|-------------|---------------------|
| `kfin_fund` | Fund house | `fund_code` (`Fund`) | Distinct from txn / inv |
| `kfin_product` | Scheme / plan | `product_code` (`Product Code`) | MFSD201/307/211/311 |
| `kfin_investor` | Person / tax entity | `investor_key` (derived PAN+name or registrar id when present) | MFSD211/311 |
| `kfin_folio` | Account | `folio` | MFSD211/311 |
| `kfin_folio_position` | Folio × product | (`folio`, `product_code`) | MFSD211/311 |
| `kfin_transaction` | Trade / corporate action | `transaction_id` | MFSD201/307 |
| `kfin_aum_snapshot` | Folio × product × as-of | (`folio`, `product_code`, `report_date`, `to_date`) | MFSD203/310 |
| `etl_source_files` | File | `path` or `sha256` | All |

No link to `amc`, `scheme`, `investor`, `folio`, or `cams_transaction` in the CAMS database.

---

## 6. Field correspondence (three-tier)

Legend: **Hypothesis** = name similarity to CAMS only; **Verified** = checked on local CSVs.

### 6.1 Transactions (MFSD201 / MFSD307)

| KFintech field | Semantic role | CAMS analog (hypothesis) | KFintech notes |
|----------------|---------------|--------------------------|----------------|
| `Product Code` | Scheme/product id | `PRODCODE` | **Verified:** equals `Fund`+`Scheme Code` |
| `Fund` | Fund house code | `AMC_CODE` | **Different encoding** (numeric vs letter) |
| `Scheme Code` | Plan within fund | `SCH_CODE` | Part of `Product Code` |
| `Folio Number` | Folio | `FOLIO_NO` | 30 unique in sample |
| `Transaction ID` | Registrar txn id | *none* (CAMS uses `AMC_CODE`+`TRXNNO`) | **Verified:** use as PK; composite string |
| `Transaction Number` | Numeric txn seq | `TRXNNO` | Not unique in pooled multi-file data |
| `NewUnqno` | Alternate id | — | **Verified:** `Transaction ID` + `0` |
| `Transaction Date` | Trade date | `TRADDATE` | DD/MM/YYYY in CSV |
| `Process Date` | Posting date | `POSTDATE` | |
| `Price` | NAV / price | `PURPRICE` | |
| `Units` | Units | `UNITS` | |
| `Amount` | Amount | `AMOUNT` | |
| `Agent Code` | ARN | `BROKCODE` | e.g. `ARN-358624` |
| `Sub-Broker Code` | Sub-broker | `SUBBROK` | |
| `PAN1` | Investor PAN | `PAN` | |
| `Investor Name` | Name | `INV_NAME` | |
| `ISIN` | ISIN | `ISIN` (via scheme) | On txn row |
| `Stamp Duty Charges` | Stamp duty | `STAMP_DUTY` | KFintech-specific column name |
| `UTR No` | Payment UTR | — | |
| `sipregslno` | SIP registration link | `SIPTRXNNO` | Present on non-SIP txns; often empty |

### 6.2 Investor master (MFSD211 / MFSD311)

| KFintech field | Semantic role | CAMS analog (hypothesis) | KFintech notes |
|----------------|---------------|--------------------------|----------------|
| `Folio` | Folio | `FOLIOCHK` | |
| `Product Code` | Product on folio | `PRODUCT` | Multiple rows per folio |
| `Fund` | Fund code | *from PRODUCT* | |
| `PAN Number` | PAN | `PAN_NO` | |
| `Investor Name` | Name | `INV_NAME` | |
| `Email` | Email | `EMAIL` | |
| `Mobile Number` | Mobile | `MOBILE_NO` | |
| `Broker Code` | ARN | `BROKER_COD` | |
| `Report Date` | Snapshot date | `REP_DATE` | |
| `Investor ID` | Registrar investor id | `UIN_NO` / similar | **Empty in sample** |
| `CommonAccNo` | Common account | — | **Empty in sample** |
| Nominee / CKYC / Aadhaar block | Compliance | Partial in WBR9 | **129 cols** vs ~101 in CAMS WBR9 sample |

### 6.3 AUM (MFSD203 / MFSD310)

| KFintech field | Semantic role | CAMS analog | Notes |
|----------------|---------------|-------------|-------|
| `Folio Number` | Folio | `FOLIOCHK` | |
| `Product Code` | Product | `PRODUCT` | |
| `Balance` | Units | `CLOS_BAL` (conceptual) | Not WBR9 file |
| `AUM` | Rupee AUM | `RUPEE_BAL` (conceptual) | |
| `NAV` | NAV | — | |
| `Report Date` / `To Date` | As-of range | `REP_DATE` | |

---

## 7. AUM and ancillary files

**MFSD203 (mailback)** and **MFSD310 (subscription)** share the 37-column “Client-Wise AUM” layout per [DistributorManual.pdf](DistributorManual.pdf) §2.4.

Your extracts include:

- 2 explicit `MFSD203_WBCUM*.csv` files (47 rows combined).
- 10 subscription `*UM2804182067.csv` files (same headers, 52 rows pooled).

Use for balance/AUM analytics only; not a substitute for transaction history or scheme master.

---

## 8. Appendix — Non-SIP MFSD catalog (manual)

**Legend — In downloads:** Y = present in `KFINTECH/extracted/` or `reports.db`; N = not seen.

### Subscription (§1.1) — non-SIP

| Code | Title | Typical format | In downloads |
|------|-------|----------------|--------------|
| MFSD301 | Daily NAV | CSV/Text | N |
| MFSD302 | Market Size Estimation | CSV/Text | N |
| MFSD303 | Ranking Report | CSV/Text | N |
| MFSD307 | Transaction Report | CSV/Text | **Y** |
| MFSD308 | NAV Report | CSV/Text | N |
| MFSD309 | Dividend & Bonus Information | Excel/DBF | N |
| MFSD310 | Client Wise AUM Report | CSV/Text | **Y** (UM* files) |
| MFSD311 | Investor Master Information | CSV/Text | **Y** (ST* files) |
| MFSD312 | Transaction Wise Investor Master | CSV/Text | N |
| MFSD315 | Purchase Rejection Report | CSV/Text | N |
| MFSD316 | Pre-Process Rejections Report | CSV/Text | N |
| MFSD339 | KYC Report | CSV/Text | N |
| MFSD345 | Redemption Payout Report | CSV/Text | N |
| MFSD347 | EUIN Remediation Report | CSV/Text | N |
| MFSD347A | OTBM Report | CSV/Text | N |
| MFSD348 | RUD Report | CSV/Text | N |
| MFSD352 | NCT Report | CSV/Text | N |

### Mailback — Procurement (§2.1)

| Code | Title | Typical format | In downloads |
|------|-------|----------------|--------------|
| MFSD201 | Transaction Report | CSV/Text | **Y** |
| MFSD211 | Investor Master Information | CSV/Text | **Y** |
| MFSD218 | Rejections Report | CSV/Text | N |
| MFSD221 | Transaction Wise Investor Master | CSV/Text | N |
| MFSD223 | Account Wise Transaction Investor Master | Excel/CSV/DBF | N |
| MFSD248 | Mail Back SOA | PDF | N |

### Mailback — Brokerage (§2.2)

| Code | Title | Typical format | In downloads |
|------|-------|----------------|--------------|
| MFSD205 | Brokerage Report | CSV/Text | N |
| MFSD206 | Brokerage Earnings Report | Excel/CSV/DBF | N |
| MFSD207 | Investor Brokerage Reports | Excel/DBF | N |
| MFSD208 | Transaction Wise Brokerage Report | Excel/DBF | N |
| MFSD222 | Brokerage Report - Cheque Number Wise | Excel/DBF | N |
| MFSD238 | Brokerage Summary Report | Excel/DBF | N |
| MFSD249 | Brokerage Consolidated Summary Report | Excel/DBF | N |
| MFSD250 | Snapshot for All Funds Report | Excel/DBF | N |
| MFSD260 | Brokerage Warrant Summary Snapshot Report | Excel/DBF | N |

### Mailback — Analytical (§2.4)

| Code | Title | Typical format | In downloads |
|------|-------|----------------|--------------|
| MFSD202 | Net AUM Report | Excel | N |
| MFSD203 | Client-Wise AUM Report | CSV/Text | **Y** |
| MFSD209 | CEO Summary | Excel | N |
| MFSD210 | Recently Exited Investors | Excel/DBF | N |
| MFSD219 | Average AUM Report | Excel | N |
| MFSD225 | Procurement Analysis | Excel | N |
| MFSD245 | Redemption Payout Report | Excel/DBF | N |

### Mailback — General (§2.5)

| Code | Title | Typical format | In downloads |
|------|-------|----------------|--------------|
| MFSD212 | Top 5000 Profitable Investors | Excel | N |
| MFSD213 | Dividend & Bonus Information | Excel/DBF | N |
| MFSD214 | Top 5 Investors | Excel | N |
| MFSD215 | Top 5 Maximum Age of Investors | Excel | N |
| MFSD217 | NAV Report | CSV/Text | N |
| MFSD232 | PAN Missing Report | CSV/Text | N |
| MFSD233 | Consolidate Report | Excel | N |
| MFSD235 | Active / Inactive Investors Report | CSV/Text | N |
| MFSD236 | Pre-Process Rejection Report | CSV/Text | N |
| MFSD237 | Transaction Wise TI-TO Report | CSV/Text | N |
| MFSD239 | KYC Report | CSV/Text | N |
| MFSD240 | INV KYC Report | CSV/Text | N |
| MFSD241 | Pending Process transaction Report | CSV/Text | N |
| MFSD242 | BSE/NSE Report | CSV/Text | N |
| MFSD246 | Folio Wise Transaction Report | CSV/Text | N |
| MFSD252 | Non-commercial Transaction Report | CSV/Text | N |

### Mailback — Special (§2.6)

| Code | Title | Typical format | In downloads |
|------|-------|----------------|--------------|
| MFSD247 | Special Reports | Varies | N |
| MFSD254 | 201 Satyug Mera Gold Plan | Excel | N |
| MFSD258 | Missing Core Banking Details | CSV/Text | N |
| MFSD262 | PAN Level KYC Report | CSV/Text | N |
| MFSD263 | Registered Bank Account Details | CSV/Text | N |

---

## 9. SIP / STP reports (deferred)

Listed for completeness; **not profiled** in this analysis.

| Code | Title | In downloads |
|------|-------|--------------|
| MFSD227 | SIP & STP Expiring Report | N |
| MFSD228 | SIP Transaction Level Rejections | N |
| MFSD229 | Closed SIP / STP Report | N |
| MFSD230 | SIP/STP Report | N |
| MFSD231 | SIP Termination/SIP Pause | N |
| MFSD243 | SIP Registration Report | **Y** (files only) |
| MFSD244 | SIP Registration Rejection Report | N |
| MFSD313 | SIP Registration Report (subscription) | **Y** |
| MFSD314 | SIP Registration Rejection Report | N |
| MFSD327 | SIP Expiry Report | N |
| MFSD331 | SIP Termination Report | N |

SIP CSV layout (e.g. MFSD313) uses columns such as `SipType`, `Frequency`, `RegSlno` — distinct from transaction/investor master layouts.

---

## 10. Open questions / gaps

1. **Scheme master:** No KFintech equivalent of CAMS WBR39 (`*R39.dbf`) in extracts. Product attributes (`Fund Description`, `ISIN`, `AssetType`) appear on transaction/investor rows only.
2. **Empty `Investor ID` / `CommonAccNo`:** May populate for other distributors or report types; do not rely on them without validation.
3. **`Transaction ID` parsing:** Structure appears compositional (scheme + folio + type + number) but no official split spec in manual — treat as opaque string.
4. **Multi-file deduplication:** Ingest must collapse 16 overlapping txn IDs between MFSD201 and MFSD307 plus repeated subscription drops.
5. **Numeric-only filenames:** Confirm `ST`/`UM` always imply MFSD311/310 via `report_no` in email metadata when naming is ambiguous.
6. **Other funds / AMCs:** Sample is mostly fund `125` (Groww); rules should be re-validated when more fund codes appear.

---

## Appendix A — CAMS vs KFintech (reference only)

| Topic | CAMS (WBR / warehouse) | KFintech (this analysis) |
|-------|------------------------|---------------------------|
| File format | DBF, short names | CSV, long headers |
| Scheme id | `PRODCODE` = letter AMC + scheme | `Product Code` = numeric `Fund` + `Scheme Code` |
| Transaction PK | `AMC_CODE` + `TRXNNO` | `Transaction ID` (opaque composite) |
| Folio in master | WBR9: folio × product rows | Same grain: folio × `Product Code` |
| Scheme master file | WBR39 | Not observed |
| Cross-registrar join | N/A | **Not designed** |

### Header count comparison

| Report role | CAMS file | CAMS fields | KFintech report | KFintech columns |
|-------------|-----------|-------------|-----------------|------------------|
| Transactions | `*R2.dbf` | 80 | MFSD201/307 | 90 |
| Investor master | `*R9.dbf` | 101 | MFSD211/311 | 129 |

---

## References

- [docs/DistributorManual.pdf](DistributorManual.pdf) — KFintech Distributor Services Manual v2.1
- [reference/cams_field_guide.md](reference/cams_field_guide.md) — CAMS WBR field guide (do not apply IDs blindly to KFintech)
- [docs/mailback_architecture.md](mailback_architecture.md) — mailback pipeline, `reports.db`
- [services/mailback/gmail/kfintech.py](../services/mailback/gmail/kfintech.py) — email metadata parsing
- Local data: `data/mailback_aws/downloads/KFINTECH/extracted/`, `data/mailback_aws/reports.db`
