# Transaction Mapping — WBR2, MFSD201, MFSD307

Cross-registrar column mapping and normalized table design for Phase 3 transaction ingestion.  
**Scope:** mapped transaction columns only — not the full WBR2 DBF (79 columns) or MFSD201/307 CSV (86 columns).

Related docs: [`Column_Mapping-WBR39_Scheme_Master.md`](Column_Mapping-WBR39_Scheme_Master.md) (Phase 1), [`Column_Mapping-Investor_Master_Reports.md`](Column_Mapping-Investor_Master_Reports.md) (Phase 2).

---

## Reports covered

| Report | Registrar | Format | Notes |
|--------|-----------|--------|-------|
| **WBR2** | CAMS | DBF from mailback | Investor transactions for a period |
| **MFSD201** | KFINTECH | CSV | Transaction report |
| **MFSD307** | KFINTECH | CSV | Same layout as MFSD201 |

Column inventories: [`notebooks/col_2.csv`](notebooks/col_2.csv) (WBR2), [`notebooks/col_201.csv`](notebooks/col_201.csv) (KFintech).

Target database: `data/ingestion/warehouse.db` — `transactions` table alongside scheme and investor tables.

---

## Source grain and unique keys

| Report | Source row grain | Verified (local data) |
|--------|------------------|------------------------|
| WBR2 | One row per transaction event | 61,148 rows in latest file |
| MFSD201 / MFSD307 | One row per transaction event | 0 duplicates per file on validated key |

### Proposed keys — validation results

These keys were considered but **rejected** on the latest WBR2 file (61,148 rows):

| Proposed key | Duplicate rows | Verdict |
|--------------|----------------|---------|
| `trxnno` alone | 834 | Not unique |
| `(amc_code, trxnno)` | 615 | Not unique |
| `(folio_no, trxnno)` | 174 | Not unique |

Duplicates are often **reversal pairs**: same `trxnno` and `seq_no`, opposite `units` and `amount` (e.g. +158.134 / −158.134 units on the same folio and product).

### Validated natural keys (within a single report file)

| Registrar | Natural key | Duplicates (latest / per file) |
|-----------|-------------|--------------------------------|
| CAMS | `(amc_code, folio_no, prodcode, trxnno, units)` | **0** |
| CAMS | `(amc_code, seq_no, units)` | **0** |
| KFINTECH | `(fund, folio_number, product_code, transaction_number, units)` | **0** per file |
| KFINTECH | `transaction_number` alone | **0** per file (small samples) |
| KFINTECH | `transaction_id` alone | **0** per file |

**Across overlapping report files** (multiple WBR2 or MFSD201 messages for different date ranges), the same transaction appears again (~61k duplicates when merging 5 WBR2 files). Ingestion must load **per source message/file** or track `source_message_id` / report window for dedup (Phase 3 — not in mapped columns).

### Warehouse primary key (recommended)

**PK:** `(registrar, amc_code, folio_no, prod_code, trxn_no, units)`

| Canonical column | WBR2 source | KFintech source |
|------------------|-------------|-----------------|
| `registrar` | `CAMS` | `KFINTECH` |
| `amc_code` | `amc_code` | `fund` |
| `folio_no` | `folio_no` | `folio_number` |
| `prod_code` | `prodcode` | `product_code` |
| `trxn_no` | `trxnno` | `transaction_number` |
| `units` | `units` | `units` |

`units` is required to distinguish reversal legs that share the same transaction number.

### Foreign keys

```
schemes (registrar, prod_code)          [Phase 1]
    ← transactions (registrar, prod_code)

folio_schemes (registrar, folio_no, prod_code)   [Phase 2]
    ← transactions (registrar, folio_no, prod_code)

folios (registrar, folio_no) → investors   [Phase 2]
    ← join for investor_name, tax_status (not stored on transactions)
```

---

## Redundancy analysis

Do **not** store on `transactions`; join master tables instead:

| Source column | Reason | Join to |
|---------------|--------|---------|
| `scheme` / `fund_description` | Scheme name in Phase 1 | `schemes.scheme_name` via `(registrar, prod_code)` |
| `inv_name` / `investor_name` | Investor in Phase 2 | `folios` → `investors.investor_name` |
| `tax_status` / `status` | Investor attribute | `investors.tax_status` via folio |
| `pan` / `pan1` / `guardpanno` | Investor identity | `investors` via folio (`investor_uid`) |

`amc_code` is kept in the PK for query convenience; it is also derivable from `prod_code` → `schemes`.

---

## Cross-registrar column mapping

### Primary key and foreign-key columns

| WBR2 | MFSD201 / MFSD307 | Description | Target column | Notes |
|------|-------------------|-------------|---------------|-------|
| `amc_code` | `fund` | AMC code | `amc_code` | part of PK |
| `folio_no` | `folio_number` | Folio number | `folio_no` | part of PK; FK → `folio_schemes` |
| `prodcode` | `product_code` | Scheme product code | `prod_code` | part of PK; FK → `schemes` |
| `trxnno` | `transaction_number` | Transaction number | `trxn_no` | part of PK |
| `units` | `units` | Units (signed for reversals) | `units` | part of PK |

### Transaction attributes

| WBR2 | MFSD201 / MFSD307 | Description | Target column | Notes |
|------|-------------------|-------------|---------------|-------|
| `trxntype` | — | Transaction type code | `trxn_type_code` | **CAMS only** |
| `trxnmode` | `transaction_mode` | Mode (N/R revert) | `trxn_mode` | |
| `trxnstat` | `transaction_status` | Status | `trxn_status` | |
| `traddate` | `transaction_date` | Trade date | `trade_date` | |
| `postdate` | `process_date` | Post / process date | `post_date` | |
| `purprice` | `price` | NAV / price | `pur_price` | |
| `amount` | `amount` | Transaction amount | `amount` | |
| `brokcode` | `agent_code` | Broker / agent code | `broker_code` | |
| `subbrok` | `sub_broker_code` | Sub-broker code | `sub_broker_code` | |
| `rep_date` | `report_date` | Report generation date | `report_date` | |
| `trxn_natur` | — | Transaction nature | `trxn_nature` | **CAMS only** |
| `tax` | `tdsamount` | Tax / TDS | `tax` | partial — KF is TDS only |
| `total_tax` | — | Total tax | `total_tax` | **CAMS only** |
| `micr_no` | — | MICR | `micr_no` | **CAMS only** |
| `remarks` | `remarks` | Remarks | `remarks` | |
| `reinvest_f` | `dividend_option` | Reinvestment / dividend option | `reinvest_flag` | loose semantic match |
| `stt` | `stt` | Securities transaction tax | `stt` | |
| `load` | `load_amount` | Exit load charges | `exit_load` | REAL, 4 decimal places |
| `trxn_type_` + `trxn_suffi` | `transaction_description` + `transaction_type` | Transaction type description | `trxn_type` | CAMS: concat fields; KF: join with space |
| `trxn_charg` | `trcharges` | Transaction charges | `trxn_charge` | |
| `siptrxnno` | `sipregslno` | SIP transaction / registration ref | `sip_trxn_no` | not `purchase_transaction_no` (often 0) |
| `euin` | `euin` | EUIN | `euin` | |
| `sys_regn_d` | `sip_regn_date` | System / SIP registration date | `sys_regn_date` | partial — SIP-related on KF |
| `ac_no` | `bank_acno` | Bank account number | `acc_no` | CSV header: `Bank Acno` |
| `bank_name` | `instrument_bank` | Bank name | `bank_name` | not `branch_name` |
| `gst_state_` | — | GST state code | `gst_state_code` | **CAMS only** |
| `igst_amoun` | — | IGST | `igst_amt` | **CAMS only** |
| `cgst_amoun` | — | CGST | `cgst_amt` | **CAMS only** |
| `sgst_amoun` | — | SGST | `sgst_amt` | **CAMS only** |
| `stamp_duty` | `stamp_duty_charges` | Stamp duty | `stamp_duty` | |

### Dropped from mapping (join master tables instead)

| WBR2 | MFSD201 / MFSD307 | Reason |
|------|-------------------|--------|
| `scheme` | `fund_description` | Join `schemes.scheme_name` |
| `inv_name` | `investor_name` | Join `folios` → `investors` |
| `tax_status` | `status` | Join `investors.tax_status` |
| `pan` | `pan1` / `guardpanno` | Join `investors` via folio |

Metadata on load: `created_at`, `updated_at`.

---

## Normalized target table

### `transactions` (single fact table)

**Primary key:** `(registrar, amc_code, folio_no, prod_code, trxn_no, units)`

**Attributes** (nullable where registrar-specific):

`trxn_type_code`, `trxn_mode`, `trxn_status`, `trade_date`, `post_date`, `pur_price`, `amount`, `broker_code`, `sub_broker_code`, `report_date`, `trxn_nature`, `tax`, `total_tax`, `micr_no`, `remarks`, `reinvest_flag`, `stt`, `exit_load`, `trxn_type`, `trxn_charge`, `sip_trxn_no`, `euin`, `sys_regn_date`, `acc_no`, `bank_name`, `gst_state_code`, `igst_amt`, `cgst_amt`, `sgst_amt`, `stamp_duty`, `created_at`, `updated_at`

No separate AMC or scheme dimension — use Phase 1 `amc` and `schemes`. No investor columns — use Phase 2 `folios` and `investors`.

---

## Dropped columns appendix

Columns present in source files but **not mapped** (no cross-registrar pair in scope).

### WBR2 — not mapped (37 columns)

`usercode`, `usrtrxno`, `brokperc`, `brokcomm`, `time1`, `trxnsubtyp`, `applicatio`, `te_15h`, `swflag`, `old_folio`, `seq_no`, `mult_brok`, `location`, `scheme_typ`, `scanrefno`, `inv_iin`, `targ_src_s`, `ticob_trty`, `ticob_trno`, `ticob_post`, `dp_id`, `eligib_amt`, `src_of_txn`, `ter_locati`, `euin_valid`, `euin_opted`, `sub_brk_ar`, `exch_dc_fl`, `src_brk_co`, `reversal_c`, `exchange_f`, `rev_remark`, `original_t`, `folio_old`, `scheme_fol`, `amc_ref_no`, `request_re`, `transmissi`

Note: `seq_no` is unique with `units` but omitted from the warehouse model in favor of the business-meaningful `(folio, prodcode, trxnno, units)` key.

### MFSD201 / MFSD307 — not mapped (58 columns)

`scheme_code`, `transaction_head`, `switch_ref._no.`, `instrument_number`, `branch_name`, `branch_transaction_no`, `brokerage_percentage`, `commission`, `report_time`, `transaction_sub`, `application_number`, `transaction_id`, `instrument_date`, `purchase_amount`, `purchase_date`, `switch_fund_date`, `transaction_flag`, `nav`, `purchase_transaction_no`, `load_percentage`, `purchase_units`, `ihno`, `branch_code`, `inward_number`, `pan2`, `nav_date`, `scheme`, `plan`, `toproductcode`, `td_trxnmode`, `clientid`, `dpid`, `rejtrnoorgno`, `subtrantype`, `atmcardstatus`, `atmcardremarks`, `nct_change_date`, `isin`, `citycategory`, `portdate`, `newunqno`, `sub_broker_arn_code`, `euin_valid_indicator`, `euin_declaration_indicator`, `assettype`, `divper`, `common_account_number`, `exchange_orgtrtype`, `electronic_transaction_flag`, `chequeclearnce`, `investorstate`, `retail_flag`, `feed_type`

Plus identity columns intentionally dropped (see redundancy): `fund_description`, `investor_name`, `status`, `pan1`, `guardpanno`.

---

## Out of scope

- WBR9 investor static, WBR39 scheme master (separate docs)
- Full file column sets beyond appendices above

Implementation: see [warehouse_ingestion.md](warehouse_ingestion.md).
