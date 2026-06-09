# Scheme Master Mapping — WBR39, KFintech Scheme Master

Cross-registrar column mapping and normalized table design for **Phase 1** (implemented).  
**Scope:** only the seven mapped columns below — not the full WBR39 DBF (~57 columns) or full KFintech CSV (~60+ columns).

**Do not confuse with WBR9** — WBR9 is investor static details; see [`Column_Mapping-Investor_Master_Reports.md`](Column_Mapping-Investor_Master_Reports.md).

---

## Reports covered

| Report | Registrar | Source | Loader |
|--------|-----------|--------|--------|
| **WBR39** | CAMS | DBF from latest message in `reports.db` | Always runs |
| **KFintech Scheme Master** | KFINTECH | CSV file path | Optional `--kfintech-scheme-master PATH` |

| Artifact | Path |
|----------|------|
| Target database | `data/ingestion/warehouse.db` |
| Schema | `databases/ingestion/scheme_master.sql` |
| Entry script | `scripts/run_ingestion.py --stage 1` (or `scripts/load_scheme_master.py`) |
| Quick column lookup | [warehouse_ingestion.md#column-mapping-reference](warehouse_ingestion.md#column-mapping-reference) |

Column inventory for WBR39 (full file): `notebooks/CAMS_Exploration.ipynb` / cleaned export `notebooks/cols_9.csv` (WBR9 file name is unrelated — use WBR39 DBF columns).

---

## Source grain and unique keys

| Report | Source row grain | Verified (local data) |
|--------|------------------|------------------------|
| WBR39 | One row per scheme product (`amc_code + sch_code`) | 7,098 rows; **0 duplicate** `prod_code` |
| KFintech Scheme Master CSV | One row per `Product Code` (after cleaning) | 24,658 raw → **19,590** loaded after filter/dedup |

WBR39 is registrar-global (not ARN-specific). One WBR39 file covers all AMCs in the mailback download.

### Normalized primary keys (implemented)

| Table | Primary key |
|-------|-------------|
| `amc` | `(registrar, amc_code)` |
| `schemes` | `(registrar, prod_code)` |

### Foreign keys

```
amc (registrar, amc_code)
    ← schemes (registrar, amc_code)

schemes (registrar, prod_code)
    ← folio_schemes (registrar, prod_code)   [Phase 2 — see investor mapping doc]
```

`registrar` values: `CAMS`, `KFINTECH` — disambiguates overlapping AMC code namespaces (e.g. CAMS `AO` vs KFintech `129`).

---

## Redundancy analysis

- **`amc` table:** extracted by deduplicating scheme rows — one row per distinct `(registrar, amc_code)`. AMC name repeats on every scheme row in the source file but is stored once per AMC.
- **`schemes` table:** one row per product code; holds scheme-level attributes (`scheme_code`, `scheme_name`, `asset_class`, `isin_no`).
- **`scheme_name`:** CAMS uses `sch_name` directly; KFintech concatenates `Scheme Description` + `Plan Description` with a space, falling back to `prod_code` if both are empty.
- **Not stored:** remaining WBR39 columns (SIP/SWP limits, switch min/max amounts, `parent_sch`, dividend flags, etc.) and unused KFintech CSV columns — out of scope for this mapping.

---

## Cross-registrar column mapping

| WBR39 (CAMS) | KFintech Scheme Master | Description | Target table.column | Transform |
|--------------|------------------------|-------------|---------------------|-----------|
| `amc_code` + `sch_code` | `Product Code` | Unique scheme code across AMCs | `schemes.prod_code` | CAMS: string concat of `amc_code` + `sch_code` |
| `amc_code` | `AMC Code` | AMC identifier | `amc.amc_code`, `schemes.amc_code` | |
| `amc` | `AMC Name` | AMC display name | `amc.amc_name` | |
| `sch_code` | `Scheme Code` | Scheme code within AMC | `schemes.scheme_code` | |
| `sch_name` | `Scheme Description` + `Plan Description` | Scheme name | `schemes.scheme_name` | KF: join with single space |
| `asset_clas` | `Fund Type` | Asset class | `schemes.asset_class` | nullable |
| `isin_no` | `ISIN Number` | ISIN | `schemes.isin_no` | nullable |

Metadata on both tables: `created_at`, `updated_at` (UTC ISO timestamp, set on each load).

---

## Normalized target tables (summary)

### `amc`

| Column | Notes |
|--------|-------|
| `registrar`, `amc_code` | PK |
| `amc_name` | |
| `created_at`, `updated_at` | |

### `schemes`

| Column | Notes |
|--------|-------|
| `registrar`, `prod_code` | PK |
| `amc_code` | FK → `amc` |
| `scheme_code`, `scheme_name` | |
| `asset_class`, `isin_no` | nullable |
| `created_at`, `updated_at` | |

---

## Downstream usage (Phase 2)

Investor master reports (WBR9 / MFSD211 / MFSD311) reference schemes by product code at the `(folio, prod_code)` grain. Phase 2 `folio_schemes` joins to this table instead of storing `sch_name` / `fund_description` again — see [`Column_Mapping-Investor_Master_Reports.md`](Column_Mapping-Investor_Master_Reports.md).

CAMS WBR9 `product` column equals Phase 1 `prod_code` (`amc_code + sch_code`).

---

## Out of scope

- WBR39 DBF columns beyond the seven mapped fields (SIP/SWP limits, switch amounts, `parent_sch`, `display_da`, etc.)
- KFintech CSV columns beyond those used in the mapping table
- Upsert / incremental merge (Phase 1 uses full replace per registrar)
- WBR9 / MFSD211 / MFSD311 investor master (separate mapping doc)
- WBR2 transaction report
