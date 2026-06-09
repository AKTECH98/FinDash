# Investor Master Mapping — WBR9, MFSD211, MFSD311

Cross-registrar column mapping and normalized table design for Phase 2 ingestion.  
**Scope:** only columns listed in this document (not the full WBR9 / MFSD211 / MFSD311 file headers).

---

## Reports covered

| Report | Registrar | Purpose |
|--------|-----------|---------|
| **WBR9** | CAMS | Investor static details (DBF) |
| **MFSD211** | KFINTECH | Investor master information (CSV) |
| **MFSD311** | KFINTECH | Investor master information (CSV; superset of MFSD211) |

**Not in scope:** WBR2 is the **transaction** report (`notebooks/col_2.csv`), not investor master.

Column inventories used for verification: `notebooks/cols_9.csv` (WBR9), `notebooks/col_211.csv`, `notebooks/col_311.csv`.

---

## Source grain and unique keys

| Report | Source row grain | Primary key in source file | Notes |
|--------|------------------|----------------------------|-------|
| WBR9 | `(foliochk, product)` | One row per folio per scheme | 1,430 rows → 561 folios; 0 duplicate `(folio, product)` pairs |
| MFSD211 / MFSD311 | `(folio, product_code)` | One row per folio per scheme | Verified on local sample: 0 duplicate pairs |

**Folio number:** repeats across scheme rows — one folio can hold many products (up to ~15 schemes per folio in WBR9 sample). It is **not** one row per folio in the raw file.

**Product code:** CAMS `product` is the same concept as Phase 1 `prod_code` (`amc_code + sch_code`). Join to `schemes(registrar, prod_code)` instead of storing `scheme_name` again.

### Normalized primary keys

| Table | Primary key |
|-------|-------------|
| `investors` | `investor_uid` |
| `folios` | `(registrar, folio_no)` |
| `folio_schemes` | `(registrar, folio_no, prod_code)` |
| `joint_holders` | `(registrar, folio_no, slot)` — slot 1 or 2 |
| `nominees` | `(registrar, folio_no, slot)` — slot 1 or 2 |

### Foreign keys

```
investors.investor_uid
    ← folios.investor_uid

folios (registrar, folio_no)
    ← folio_schemes (registrar, folio_no)
    ← joint_holders (registrar, folio_no)
    ← nominees (registrar, folio_no)

schemes (registrar, prod_code)   [Phase 1]
    ← folio_schemes (registrar, prod_code)
```

---

## Redundancy analysis (WBR9 verified)

For a given `(registrar, folio_no)`, these fields are **identical on every scheme row**:

- Investor identity and contact: `pan_no`, `inv_name`, address, `email`, `mobile_no`, `inv_dob`, `occupation`, `tax_status`
- Bank details: `bank_name`, `ac_no`, `branch`, `ac_type`, bank address fields
- Joint holders and nominees

Fields that **vary per `(folio, product)` row**:

- `product` / `product_code`
- `broker_code`
- `report_date`
- `sch_name` / `fund_description` → redundant with Phase 1 `schemes`; do not store on `folio_schemes`

**Normalization choice:** joint holders and nominees attach to **`folios`** `(registrar, folio_no)`, not to each `folio_schemes` row. Collapse repeated values once per folio on load.

---

## Cross-registrar column mapping

### `investors` table

| WBR9 | MFSD211 / MFSD311 | Description | Target column | KFintech gap |
|------|-------------------|-------------|---------------|--------------|
| `inv_name` | `investor_name` | Investor name | `investor_name` | |
| `pan_no` | `pan_number` | PAN | `pan_no` | |
| `guard_pan` | `guardpanno` | Guardian PAN (minors) | `guard_pan` | |
| `inv_dob` | `date_of_birth` | Date of birth | `inv_dob` | |
| `email` | `email` | Email | `email` | |
| `mobile_no` | `mobile_number` | Mobile | `inv_mob_no` | |
| `phone_off` | `phone_office` | Office phone | `phone_office` | |
| `phone_res` | `phone_residence` | Residence phone | `phone_residence` | |
| `occupation` | `occupation_description` | Occupation | `inv_occupation` | |
| `tax_status` | `statusdesc` | Tax status | `tax_status` | |
| `address1` | `address_#1` | Address line 1 | `address1` | |
| `address2` | `address_#2` | Address line 2 | `address2` | |
| `address3` | `address_#3` | Address line 3 | `address3` | |
| `city` | `city` | City | `city` | |
| `pincode` | `pincode` | Pincode | `pincode` | |

Derived: `investor_uid` (see rules below). Metadata: `created_at`, `updated_at`.

---

### `folios` table

| WBR9 | MFSD211 / MFSD311 | Description | Target column | KFintech gap |
|------|-------------------|-------------|---------------|--------------|
| `foliochk` | `folio` | Folio number (repeats per scheme row) | `folio_no` | |
| — | — | Link to investor | `investor_uid` | derived |
| `bank_name` | `bank_name` | Bank name | `bank_name` | |
| `branch` | `branch` | Bank branch | `bank_branch` | MFSD211: no `branch` column |
| `ac_type` | `account_type` | Account type | `account_type` | |
| `ac_no` | `bankaccno` | Bank account number | `account_no` | |
| `b_address1` | `bank_address_#1` | Bank address 1 | `bank_add1` | |
| `b_address2` | `bank_address_#2` | Bank address 2 | `bank_add2` | |
| `b_address3` | `bank_address_#3` | Bank address 3 | `bank_add3` | |
| `b_city` | `bank_city` | Bank city | `bank_city` | |
| `b_pincode` | — | Bank pincode | `bank_pincode` | **No KFintech column** |

Metadata: `created_at`, `updated_at`.

---

### `folio_schemes` table

| WBR9 | MFSD211 / MFSD311 | Description | Target column | Notes |
|------|-------------------|-------------|---------------|-------|
| `foliochk` | `folio` | Folio | `folio_no` | part of PK |
| `product` | `product_code` | Scheme product code | `prod_code` | CAMS `product` = Phase 1 `prod_code` |
| `broker_cod` | `broker_code` | Broker / ARN code for this folio+scheme | `broker_code` | |
| `rep_date` | `report_date` | Report generation date | `report_date` | |
| `sch_name` | `fund_description` | Scheme name in file | — | **Do not store**; join `schemes` on `(registrar, prod_code)` |

Metadata: `created_at`, `updated_at`.

This table answers: *which investor (via `folios`) holds which scheme under which broker*.

---

### `joint_holders` table (folio-level, `slot` = 1 or 2)

| Slot | WBR9 | MFSD211 / MFSD311 | Description | Target column | KFintech gap |
|------|------|-------------------|-------------|---------------|--------------|
| 1 | `jnt_name1` | `joint_name_1` | Joint holder 1 name | `joint_holder_name` | |
| 1 | `joint1_pan` | `pan2` | Joint holder 1 PAN | `joint_pan` | |
| 2 | `jnt_name2` | `joint_name_2` | Joint holder 2 name | `joint_holder_name` | MFSD211: no `joint_name_2` |
| 2 | `joint2_pan` | `pan3` | Joint holder 2 PAN | `joint_pan` | MFSD211: no `pan3` |

Primary key: `(registrar, folio_no, slot)`.

---

### `nominees` table (folio-level, `slot` = 1 or 2)

| Slot | WBR9 | MFSD211 / MFSD311 | Description | Target column | KFintech gap |
|------|------|-------------------|-------------|---------------|--------------|
| 1 | `nom_name` | `nominee` | Nominee name | `nom_name` | |
| 1 | `relation` | `nominee_relation` | Relation to investor | `nom_relation` | |
| 1 | `nom_addr1` | `nominee_address1` | Address 1 | `nom_addr1` | |
| 1 | `nom_addr2` | `nominee_address2` | Address 2 | `nom_addr2` | |
| 1 | `nom_addr3` | `nominee_address3` | Address 3 | `nom_addr3` | |
| 1 | `nom_city` | `nominee_city` | City | `nom_city` | |
| 1 | `nom_state` | `nominee_state` | State | `nom_state` | |
| 1 | `nom_pincod` | `nominee_pin_code` | Pincode | `nom_pincode` | |
| 1 | `nom_ph_off` | — | Phone (office) | `nom_ph_off` | **No KFintech column** |
| 1 | `nom_ph_res` | `nominee_phone_residence` | Phone (residence) | `nom_ph_res` | MFSD211 only: **no column** |
| 1 | `nom_email` | `nominee_email` | Email | `nom_email` | |
| 1 | `nom_percen` | `nominee_ratio` | Share percentage | `nom_percentage` | |
| 2 | `nom2_name` | `nominee2` | Nominee 2 name | `nom_name` | |
| 2 | `nom2_relat` | `nominee2_relation` | Relation | `nom_relation` | |
| 2 | `nom2_addr1` | `nominee2_address1` | Address 1 | `nom_addr1` | |
| 2 | `nom2_addr2` | `nominee2_address2` | Address 2 | `nom_addr2` | |
| 2 | `nom2_addr3` | `nominee2_address3` | Address 3 | `nom_addr3` | |
| 2 | `nom2_city` | `nominee2_city` | City | `nom_city` | |
| 2 | `nom2_state` | `nominee2_state` | State | `nom_state` | |
| 2 | `nom2_pinco` | `nominee2_pin_code` | Pincode | `nom_pincode` | |
| 2 | `nom2_ph_of` | — | Phone (office) | `nom_ph_off` | **No KFintech column** |
| 2 | `nom2_ph_re` | `nominee2_phone_residence` | Phone (residence) | `nom_ph_res` | MFSD211 only: **no column** |
| 2 | `nom2_email` | `nominee2_email` | Email | `nom_email` | |
| 2 | `nom2_perce` | `nominee2_ratio` | Share percentage | `nom_percentage` | |

Primary key: `(registrar, folio_no, slot)`.

**Previous doc error fixed:** nominee slot 2 columns were incorrectly mapped to the same target names as slot 1 (`nom_name`, `nom_relation`, …). They share column **names** in the `nominees` table but are distinguished by `slot = 2`.

---

## Normalized target tables (summary)

### 1. `investors` — registrar-agnostic identity

| Column | Notes |
|--------|-------|
| `investor_uid` | PK; derived |
| `investor_name`, `pan_no`, `guard_pan`, `inv_dob`, `email`, `inv_mob_no` | |
| `phone_office`, `phone_residence`, `inv_occupation`, `tax_status` | |
| `address1`, `address2`, `address3`, `city`, `pincode` | |
| `created_at`, `updated_at` | |

### 2. `folios` — one row per folio per registrar

| Column | Notes |
|--------|-------|
| `registrar`, `folio_no` | PK |
| `investor_uid` | FK → `investors` |
| `bank_name`, `bank_branch`, `account_type`, `account_no` | |
| `bank_add1`, `bank_add2`, `bank_add3`, `bank_city`, `bank_pincode` | |
| `created_at`, `updated_at` | |

### 3. `folio_schemes` — folio × scheme × broker

| Column | Notes |
|--------|-------|
| `registrar`, `folio_no`, `prod_code` | PK |
| `broker_code`, `report_date` | |
| `created_at`, `updated_at` | |

FK: `(registrar, folio_no)` → `folios`; `(registrar, prod_code)` → `schemes`.

### 4. `joint_holders` — folio-level, slots 1–2

| Column | Notes |
|--------|-------|
| `registrar`, `folio_no`, `slot` | PK |
| `joint_holder_name`, `joint_pan` | |
| `created_at`, `updated_at` | |

### 5. `nominees` — folio-level, slots 1–2

| Column | Notes |
|--------|-------|
| `registrar`, `folio_no`, `slot` | PK |
| `nom_name`, `nom_relation` | |
| `nom_addr1`, `nom_addr2`, `nom_addr3`, `nom_city`, `nom_state`, `nom_pincode` | |
| `nom_ph_off`, `nom_ph_res`, `nom_email`, `nom_percentage` | |
| `created_at`, `updated_at` | |

---

## Investor UID rules

Used to deduplicate investors across registrars and brokers.

1. **Primary (PAN holder):** `I-{PAN}` — PAN uppercased and stripped  
   Example: `I-ADUPL7858C`

2. **Minor (no PAN, has guardian):** `G-{guard_pan}-norm(investor_name)`  
   - `norm(name)`: lowercase, trim, collapse whitespace to `_`, remove characters except alphanumeric and `_`  
   Example: `G-ADUPL7858C-divyansh_lahane`

3. **Exclude** the folio/investor if there is no PAN **and** no usable `(guard_pan + investor_name)` pair.

WBR9 sample: 37 rows with empty `pan_no` but valid `guard_pan` (minors) → use rule 2.

---

## Out of scope

- **WBR2** transaction report and its columns
- Unmapped file columns: CKYC, Aadhaar, demat flags, balances (`clos_bal`, `rupee_bal`), `nom3_*` (third nominee on full WBR9 / MFSD311), IFSC, holding mode, EUIN, etc.
- `scheme_name` on `folio_schemes` — use Phase 1 `schemes` table instead

Implementation: see [warehouse_ingestion.md](warehouse_ingestion.md).

---

## Load notes

- **Source file grain:** `(folio, prod_code)` — one insert per source row into `folio_schemes`; collapse investor/bank/joint/nominee once per `(registrar, folio_no)`.
- **MFSD211 vs MFSD311:** prefer MFSD311 when both exist (has joint holder 2 and extra nominee phone columns).
