# API reference (`vibe` branch)

Base URL: `http://localhost:8000` (or `NEXT_PUBLIC_API_URL`).

Interactive OpenAPI UI: http://localhost:8000/api/docs

## Shared query parameters

| Parameter | Values | Used on |
|-----------|--------|---------|
| `arn` | `ALL` (default) or broker code e.g. `ARN-261854` | Most data endpoints |
| `registrar` | `ALL`, `CAMS`, `KFINTECH` | Overview, AUM, portfolio, transactions, clients, schemes |

ARN filters rows where `broker_code` matches. Client list uses `EXISTS` on portfolios when `arn` is set (see [multi-arn.md](multi-arn.md)).

Pagination: `page` (default 1), `limit` (per-endpoint max).

---

## Health

### `GET /api/health`

No query parameters.

**Response:** `{ "status": "ok", "service": "Financial Dashboard API" }`

---

## ARNs

### `GET /api/arns`

Distinct `broker_code` values from portfolios (non-empty).

**Response:** `{ "arns": ["ARN-261854", "ARN-358624", ...] }`

---

## Overview

### `GET /api/overview`

Dashboard KPIs.

| Parameter | Default | Description |
|-----------|---------|-------------|
| `registrar` | `ALL` | Filter portfolios/transactions/SIPs |
| `arn` | `ALL` | Filter by broker code |

**Response fields:** `total_aum`, `client_count`, `scheme_count`, `transaction_count`, `recent_transactions_30d`, `active_sips`, `aum_by_registrar`, `top_schemes`

**Example:** `GET /api/overview?arn=ARN-261854&registrar=ALL`

---

## AUM

### `GET /api/aum`

AUM grouped by dimension (latest portfolio rows per folio+scheme+registrar).

| Parameter | Default | Description |
|-----------|---------|-------------|
| `group_by` | `scheme` | `amc`, `scheme`, `client`, `city` |
| `registrar` | `ALL` | |
| `arn` | `ALL` | |

**Response:** `group_by`, `registrar`, `total_aum`, `data[]` with `label`, `registrar`, `folio_count`, `client_count`, `aum`, `total_units`

### `GET /api/aum/growth`

AUM over time using **as-of** reconstruction on **report as-of dates**: the timeline uses distinct `aum_snapshots.snapshot_date` values when any snapshots exist for the filter; only if there are no snapshots does it fall back to distinct `portfolios.report_date`. For each date `D`, each holding uses the latest `aum_snapshots` row on or before `D`, otherwise the latest `portfolios` row. The terminal point uses `MAX(snapshot_date)` when snapshots exist, else the latest portfolio `report_date`, aligned with dashboard Total AUM.

| Parameter | Default | Description |
|-----------|---------|-------------|
| `registrar` | `ALL` | |
| `arn` | `ALL` | |

**Response:** `registrar`, `current_aum`, `latest_date`, `series[]` (each row: `snapshot_date`, `registrar`, `aum`, `folios`)

### `GET /api/aum/by-amc`

AUM rolled up by AMC (same latest-portfolio CTE as `/api/aum`).

| Parameter | Default | Description |
|-----------|---------|-------------|
| `registrar` | `ALL` | |
| `arn` | `ALL` | |

**Response:** `{ "data": [{ "amc_code", "registrar", "scheme_count", "folio_count", "aum" }] }`

---

## Portfolio

### `GET /api/portfolio`

Current holdings with cost basis and unrealized gain.

| Parameter | Default | Description |
|-----------|---------|-------------|
| `registrar` | `ALL` | |
| `arn` | `ALL` | |
| `client` | `""` | Substring match on `investor_name` |
| `scheme` | `""` | Substring match on `scheme_name` |
| `amc` | `""` | Exact `amc_code` |
| `page` | `1` | |
| `limit` | `50` | Max 500 |

**Response:** `page`, `limit`, `total`, `data[]` (holdings with `cost_basis`, `unrealized_gain`, `gain_pct`)

### `GET /api/portfolio/summary`

Aggregated totals per client (latest holdings).

| Parameter | Default | Description |
|-----------|---------|-------------|
| `registrar` | `ALL` | |
| `arn` | `ALL` | |

**Response:** `{ "data": [{ "investor_name", "pan", "registrar", "scheme_count", "total_value", "as_of" }] }`

---

## Transactions

### `GET /api/transactions`

Paginated transaction history.

| Parameter | Default | Description |
|-----------|---------|-------------|
| `registrar` | `ALL` | |
| `arn` | `ALL` | |
| `client` | `""` | Investor name substring |
| `scheme` | `""` | Scheme name substring |
| `trxn_type` | `""` | e.g. `Purchase`, `Redemption`, `SIP`, `Switch` |
| `date_from` | `""` | `trade_date >=` |
| `date_to` | `""` | `trade_date <=` |
| `amc` | `""` | Exact AMC code |
| `page` | `1` | |
| `limit` | `50` | Max 500 |

**Response:** `page`, `limit`, `total`, `data[]`, `summary_by_type[]`

### `GET /api/transactions/types`

Distinct `trxn_type` values. No filters.

**Response:** `{ "types": ["Purchase", "SIP", ...] }`

---

## Clients

### `GET /api/clients`

Investors with **current holdings** (latest portfolio row per folio+scheme), joined to `client_master`. `total` matches Overview `client_count`: distinct `client_uid` with `pan_status = ok`.

| Parameter | Default | Description |
|-----------|---------|-------------|
| `registrar` | `ALL` | |
| `arn` | `ALL` | Clients with holdings under ARN |
| `search` | `""` | Name, PAN, `client_uid`, or email substring |
| `city` | `""` | City substring |
| `page` | `1` | |
| `limit` | `50` | Max 500 |

**Row fields:** `client_uid` (`P-{PAN}` when own PAN is valid, including minors with a child PAN; `G-{guardian}-{name}` only when there is no valid own PAN; `TMP-…` when PAN is missing), `pan_status` (`ok` \| `needs_update`), `guardian_pan`, plus contact/KYC and `scheme_count`, `total_aum`.

### `GET /api/clients/by-uid/{client_uid}`

Full profile by stable `client_uid` (use `/api/clients/{pan}` when `client_uid` is `P-{pan}`).

### `GET /api/clients/{pan}`

Full profile for one PAN (alias when `client_uid` is `P-{pan}`).

| Parameter | Default | Description |
|-----------|---------|-------------|
| `arn` | `ALL` | Scope holdings, SIPs, transactions |

**Response:** `client`, `holdings[]`, `sips[]`, `transaction_summary[]`, `recent_transactions[]`

**404** if PAN not in `client_master`.

---

## Schemes

### `GET /api/schemes`

Scheme master (optionally limited to schemes present in portfolios for an ARN).

| Parameter | Default | Description |
|-----------|---------|-------------|
| `registrar` | `ALL` | |
| `arn` | `ALL` | `EXISTS` on portfolios |
| `search` | `""` | Scheme name or code |
| `scheme_type` | `""` | Type substring |
| `amc` | `""` | AMC code |
| `page` | `1` | |
| `limit` | `100` | Max 1000 |

**Response:** `page`, `limit`, `total`, `data[]`, `scheme_types[]`

---

## Capital gains

### `GET /api/capital-gains`

Capital gains rows (primarily from KFintech MFSD307; CAMS CG not ingested on `vibe`).

| Parameter | Default | Description |
|-----------|---------|-------------|
| `arn` | `ALL` | No `registrar` param on this route |
| `client` | `""` | |
| `scheme` | `""` | |
| `gain_type` | `""` | `STCG` or `LTCG` |
| `date_from` | `""` | |
| `date_to` | `""` | |
| `page` | `1` | |
| `limit` | `50` | Max 500 |

**Response:** `page`, `limit`, `total`, `data[]`, `summary[]`, `by_client[]`, `note` (data availability message)

---

## ETL

### `POST /api/etl/run`

Starts ETL subprocess (`backend/etl/run_etl.py`). No body.

**Response:** `{ "status": "started", "pid": ..., "message": "..." }`

### `GET /api/etl/status`

Last row from `etl_runs` (read-write DB connection).

**Response:** Run record or `{ "status": "never_run", ... }`

### `GET /api/etl/history`

Last 10 ETL runs (id, timestamps, status, file/row counts).

**Response:** `{ "data": [...] }`

---

## Errors

- **404** — Client PAN not found
- **422** — Invalid query parameter types (FastAPI validation)
- **500** — Unhandled server errors (check API logs)

Database path: `data/warehouse.db` (see [database.md](database.md)).
