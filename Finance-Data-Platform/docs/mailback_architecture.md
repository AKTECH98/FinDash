# Mailback architecture

Developer reference for the CAMS/KFintech mailback pipeline, persistence, and dashboards. Operational AWS steps (IAM, Lambda packaging, Gmail OAuth) stay in [aws_mailback_runbook.md](aws_mailback_runbook.md) and [aws_lambda_setup_guide.md](aws_lambda_setup_guide.md).

**Related:** [services/mailback/README.md](../services/mailback/README.md) · [Mailback Dashboard UI](../apps/streamlit/mailback_dashboard/README.md) · [Repository README](../README.md)

---

## Overview

Mailback ingests registrar report emails (CAMS and KFintech), downloads ZIPs to S3 from **AWS Lambda**, and on your machine **syncs from S3**, **extracts** ZIPs, and fills **SQLite** for the Streamlit dashboard.

| Component | Role |
|-----------|------|
| **Lambda** | Gmail search, download, S3 upload, run manifest to S3 |
| **Local pipeline** | S3 sync, sidecar ingest, ZIP extract, `reports.db` updates |
| **Streamlit** | Thin UI: Lambda run analytics + local report overview |
| **Use cases** | Orchestration and reads without importing Streamlit |

**Guardrails (current repo):** Core flow stays **Lambda → S3 → local sync/extract → SQLite → Streamlit**. Streamlit is not replaced by FastAPI/React in this phase.

---

## End-to-end flow

```mermaid
flowchart TB
  Gmail[Gmail API]
  Lambda[AWS Lambda ProcessStage]
  S3Reports[(S3 delivered_reports/)]
  S3Runs[(S3 _runs/*.json)]
  LocalSync[SyncFromS3Stage]
  LocalRuns[data/mailback_aws/_runs]
  Extract[ExtractStage]
  ReportsDB[(reports.db)]
  NormTables[(pipeline_runs run_messages run_files)]
  STLambda[Streamlit Lambda runs tab]
  STLocal[Streamlit Local reports tab]

  Gmail --> Lambda
  Lambda --> S3Reports
  Lambda --> S3Runs
  S3Reports --> LocalSync
  S3Runs --> LocalSync
  LocalSync --> LocalRuns
  LocalSync --> NormTables
  LocalSync --> Extract
  Extract --> ReportsDB
  Extract --> NormTables
  LocalRuns --> STLambda
  ReportsDB --> STLocal
  NormTables --> STLocal
```

1. **Lambda** runs on a schedule or manual invoke; writes ZIPs and `.zip.meta.json` under `delivered_reports/` and a per-run JSON under `delivered_reports/_runs/{run_id}.json`.
2. **Local sync** (`./scripts/sync_downloads.sh` or dashboard **Refresh**) pulls new S3 objects and copies run manifests into `data/mailback_aws/_runs/`.
3. **Extract** reads sidecars, updates `reports`, extracts ZIPs, removes local ZIP files.
4. **Dashboard** reads manifests for the Lambda tab and SQLite for the Local reports tab.

---

## Directory layout

| Path | Purpose |
|------|---------|
| `config/.env` | `S3_BUCKET_NAME`, `ZIP_PASSWORDS`, `GMAIL_QUERY`, etc. |
| `config/tokens/gmail.json` | Gmail OAuth (also mirrored to S3 for Lambda) |
| `data/mailback_aws/reports.db` | Local SQLite (gitignored) |
| `data/mailback_aws/_runs/*.json` | Cached run manifests (Lambda + failed local runs) |
| `data/mailback_aws/downloads/` | Synced ZIPs and extracted files |
| `databases/mailback/schema.sql` | Schema source of truth |
| `services/mailback/` | Backend implementation |
| `apps/streamlit/mailback_dashboard/` | Streamlit UI |

Paths resolve via [`shared/paths.py`](../shared/paths.py) (`data_dir("mailback_aws")`, `schema_path("mailback")`).

---

## SQLite schema

Applied when [`ReportDB`](../services/mailback/storage/report_database.py) opens `reports.db` (`CREATE TABLE IF NOT EXISTS` + [`apply_reports_migrations()`](../services/mailback/storage/report_database.py)).

### DB normalization roadmap

| Phase | Status |
|-------|--------|
| Phase 1 normalization | Done |
| Phase 2 light | Done |
| Phase 2 Full (table split) | **Done** |
| **Phase 3** (pipeline junction tables; drop `mailback_*` mirrors) | **Done** |

### Physical tables (Phase 2 Full)

| Table | Purpose |
|-------|---------|
| **`messages`** | One row per Gmail `message_id`: subject, Gmail verification fields, `file_origin`, download lifecycle, soft delete |
| **`report_metadata`** | CAMS/KFintech fields (1:1 with `messages`): `broker_code`, report dates, `report_no`, … |
| **`message_files`** | Operational paths (1:N): `local_path`, `file_role` (`zip` \| `extracted` \| `download`) |

[`ReportDB`](../services/mailback/storage/report_database.py) writes **only** these physical tables. Legacy wide columns (`zip_path`, `extracted_path`, `downloaded_paths`) are aggregated in the **`reports` VIEW** for backward-compatible reads.

`apply_reports_migrations()` drops **`reports_legacy`** if present (Phase 2 Full is the only supported layout).

### `reports` (compatibility VIEW)

One logical row per Gmail `message_id`. Dashboard queries always read `FROM reports`. **Do not UPDATE the view** — use `ReportDB` writers.

| Legacy column | Source |
|---------------|--------|
| `zip_path` | `message_files` where `file_role = 'zip'` |
| `extracted_path` | `GROUP_CONCAT(local_path)` for `file_role = 'extracted'` |
| `downloaded_paths` | `GROUP_CONCAT(local_path)` for all files |
| Other columns | `messages` + `report_metadata` join |

**Email column semantics (Phase 1 normalization):**

| Column | Meaning |
|--------|---------|
| `broker_code` | Broker/agent code parsed from extracted CAMS DBF / KFintech CSV (local extract only); see per-report column map in [`broker_code_registry.py`](../services/mailback/storage/broker_code_registry.py) |
| `from_date` / `to_date` | Report period; filled from email metadata when present, otherwise inferred from extracted files via [`report_date_registry.py`](../services/mailback/storage/report_date_registry.py) |
| `distributor_email` | **VIEW alias** of `report_metadata.broker_code` (dashboard filter identity) |
| `gmail_sender` | Gmail From header (e.g. `donotreply@camsonline.com`) |
| `gmail_to` | Gmail To header (mailbox recipient; verification only, not the dashboard filter) |

Do not confuse `gmail_sender` (registrar From) with `broker_code` / `distributor_email` (broker identity from report files) or `gmail_to` (mailbox recipient).

### Phase 2 light (implemented)

| Change | Detail |
|--------|--------|
| Email Preview inspector | Local mode shows **Broker code** (`broker_code` / VIEW `distributor_email`) separately from Gmail **From** (`Sender` / `gmail_sender`) and **Gmail To** (`gmail_to`) |
| Local files table | Inspector loads [`query_local_message_files()`](../services/mailback/queries/dashboard_queries.py) from `v_local_email_files` (filename, paths, status) |
| Manifest sync dedupe | [`sync_manifest_path()`](../services/mailback/storage/normalized_store.py) skips upsert when another Lambda run already has the same email `message_id` fingerprint; re-sync of the **same** `run_id` still updates |

### Phase 3 (implemented)

Phase 3 replaces duplicate manifest mirror tables with slim run junction tables. Canonical Gmail/file/metadata fields live **only** in `messages`, `report_metadata`, and `message_files`. Run tables store outcomes per Lambda or local sync run — **no `s3_key`**, **no manifest file paths**, and **no duplicated profile columns**.

```mermaid
erDiagram
    pipeline_runs ||--o{ run_messages : contains
    pipeline_runs ||--o{ run_files : contains
    messages ||--o| report_metadata : has
    messages ||--o{ message_files : has
    messages ||--o{ run_messages : referenced_by
    messages ||--o{ run_files : referenced_by

    pipeline_runs {
        TEXT run_id PK
        TEXT source
        TEXT started_at
        TEXT finished_at
        TEXT status
        TEXT search_window
        INT total_scanned
        INT total_downloaded
        INT total_skipped
        INT total_failed
    }

    messages {
        TEXT message_id PK
        TEXT subject
        TEXT gmail_sender
        TEXT gmail_to
        TEXT download_status
    }

    report_metadata {
        TEXT message_id PK
        TEXT distributor_email
        TEXT report_no
    }

    message_files {
        INT id PK
        TEXT message_id FK
        TEXT filename
        TEXT local_path
        TEXT file_role
    }

    run_messages {
        TEXT run_id PK_FK
        TEXT message_id PK_FK
        INT eligible
        TEXT reason
        INT files_queued
        INT downloaded_new
        INT skipped_s3
        INT failed
    }

    run_files {
        TEXT run_id PK_FK
        TEXT message_id PK_FK
        TEXT source_name PK
        TEXT outcome
    }
```

| Table / view | Purpose |
|--------------|---------|
| **`pipeline_runs`** | Run header: `run_id`, `source` (`lambda` \| `local`), times, counters, errors — no manifest path columns |
| **`run_messages`** | `(run_id, message_id)` + pipeline counters (`eligible`, `reason`, `files_queued`, …) |
| **`run_files`** | `(run_id, message_id, source_name)` + `outcome` only — paths live in `message_files` |
| **`v_run_message_detail`** | `run_messages` JOIN `messages` LEFT JOIN `report_metadata` for per-run inspection |

**Explicitly excluded from SQLite:** `s3_key` on any table; paths to `_runs/*.json` or S3 manifest keys; duplicate file paths on run rows.

Upserts via [`normalized_store.py`](../services/mailback/storage/normalized_store.py):

- After S3 manifest sync: `sync_manifest_directory_to_db` (reads `_runs/*.json` from disk; does **not** store JSON paths in SQLite)
- After successful local pipeline: `record_local_pipeline_run` (`source = local`)

The `local_reports` snapshot pattern and `mailback_*` mirror tables are removed. One-time migration: [`scripts/migrate_reports_db_phase3.py`](../scripts/migrate_reports_db_phase3.py).

| Need | Query surface |
|------|---------------|
| Each Lambda run | `pipeline_runs WHERE source='lambda'` |
| Emails in a run | `run_messages WHERE run_id=?` or `v_run_message_detail` |
| File outcomes in a run | `run_files WHERE run_id=?` |
| Downloaded file metadata & paths | `message_files` via `reports` or `v_local_email_files` |
| Local download run | `pipeline_runs WHERE source='local'` |

Duplicate manifests are logged at INFO and not written; use [`scripts/prune_mailback_runs.py`](../scripts/prune_mailback_runs.py) to clean up historical duplicates.

---

## Local extract failures

[`ExtractStage`](../services/mailback/pipeline/stages/extract_stage.py) records per-file outcomes in `reports.db`:

| Outcome | `download_status` | `download_error` prefix | ZIP kept on disk? |
|---------|-------------------|-------------------------|-------------------|
| Success | `extracted` | — | No (deleted after extract) |
| Wrong password | `failed` | `wrong_password:` | Yes (retry after `ZIP_PASSWORDS` fix) |
| HTML/PDF masquerading as ZIP | `failed` | `not_zip:` | Yes |
| Corrupt ZIP | `failed` | `corrupt:` | Yes |
| Non-ZIP attachment (e.g. `.xls`) | `failed` | `non_zip_attachment:` | Yes |

Implementation: [`record_extract_failure`](../services/mailback/storage/sidecar_ingest.py) upserts the sidecar profile, sets `download_status = failed`, and increments `download_attempts` on re-runs. Local `pipeline_runs.total_failed` remains an aggregate counter; per-message detail is in `messages.download_error`.

Dashboard: **Email Preview → Failed** tab and the inspector panel show `download_error`.

## ZIP-only storage policy

Lambda and S3 only accept real ZIP archives going forward:

1. **Queue:** attachment specs skip non-`.zip` filenames ([`downloadables.py`](../services/mailback/gmail/downloadables.py)).
2. **Download:** saved files must have PK zip magic bytes ([`file_downloader.py`](../services/mailback/download/file_downloader.py)).
3. **Upload:** `upload_download_tree` uploads only `.zip` and `.zip.meta.json` ([`s3_sync.py`](../services/mailback/aws/s3_sync.py)).

---

## Optional future work / TODO

- Migrate dashboard SQL from the `reports` VIEW to explicit joins on `messages` / `report_metadata` / `message_files`
- Pie charts from normalized tables instead of `reports.report_no`
- **TODO:** One-time cleanup of legacy non-ZIP keys already on S3 under `delivered_reports/` (e.g. `.xls`, HTML/PDF saved as `.zip` before this policy). No automated cleanup yet; local extract now records them as `failed`.

---

## Run manifest format

JSON files named `{run_id}.json` (e.g. `20260525T120000Z.json`). `run_id` is generated at run start from a UTC ISO timestamp ([`generate_run_id`](../services/mailback/models/run_manifest.py)).

### Schema v2 (slim manifests, `manifest_schema_version: 2`)

New Lambda runs write deduplicated manifests via [`RunSummary.to_manifest_dict`](../services/mailback/aws/run_summary.py):

| Location | Fields |
|----------|--------|
| **`*.zip.meta.json` sidecar** | Canonical email profile: `subject`, `mail_received_at`, Gmail IDs, `gmail_sender`, `snippet`, parsed `metadata` |
| **`emails[]` in run manifest** | Always: `message_id`, `eligible`, `reason`, pipeline counters. Profile fields only when **no file outcome** (no sidecar exists, e.g. No Content) |
| **`files[]` in run manifest** | `message_id`, `source_name`, `s3_key`, `outcome` (no duplicated `subject`) |

Dashboard and DB sync enrich slim rows from local sidecars via [`sidecar_enrich.enrich_run_summary`](../services/mailback/manifest/sidecar_enrich.py). Legacy manifests without `manifest_schema_version` load unchanged.

### Legacy fields (still used by UI and loaders)

| Field | Meaning |
|-------|---------|
| `gmail_fetched` | Messages scanned |
| `emails_with_files` | Messages with downloadables |
| `files_matched` | Files queued |
| `downloaded_new` | New downloads this run |
| `skipped_s3` | Already on S3 |
| `failed` | Download failures |
| `started_at` / `finished_at` | Run window |
| `search_window` | Gmail date filter label |
| `emails[]` | Per-message rows (`message_id`, `reason`, counters, …) |
| `files[]` | Per-file rows (`s3_key`, `outcome`, …) |

### Additive normalized fields

| Field | Meaning |
|-------|---------|
| `run_id` | Stable id (matches filename stem) |
| `source` | `lambda` or `local` |
| `status` | `success`, `failed`, or inferred `pending` |
| `total_scanned` / `total_downloaded` / … | Counter aliases mapped to legacy names in [`RunManifest`](../services/mailback/models/run_manifest.py) |
| `error_type` / `error_message` | Present on failed runs |
| `stage` | Pipeline stage label when known |
| `failed_at` | Failure time (mapped to `finished_at` in the manifest model) |

Loaders: [`load_run_manifest_with_raw`](../services/mailback/models/run_manifest.py) → [`manifest_to_run_summary`](../services/mailback/models/run_manifest.py) for dashboard flattening in [`dashboard_store.py`](../services/mailback/manifest/dashboard_store.py).

### When manifests are written

| Event | Where | `source` |
|-------|--------|----------|
| Lambda success | S3 `delivered_reports/_runs/{run_id}.json` | `lambda` |
| Lambda failure | Same S3 path (failed payload) | `lambda` |
| Local **Refresh** success | `pipeline_runs` row in SQLite (`source=local`); optional `_runs/` cache unchanged | `local` |
| Local **Refresh** failure | `data/mailback_aws/_runs/{run_id}.json` | `local` |

Failed local manifests usually have empty `emails` and `files`; the UI shows a warning when such a run is selected.

`latest.json` under `_runs/` is ignored when listing manifests.

---

## Dashboard data paths

### Lambda runs tab

- **Input:** `data/mailback_aws/_runs/*.json` (synced from S3).
- **Code:** [`load_runs_directory`](../services/mailback/manifest/dashboard_store.py) → DataFrames; [`get_lambda_run_history`](../services/mailback/use_cases/get_lambda_run_history.py) for filtering and KPI helpers.
- **Not** [`dashboard_queries.py`](../services/mailback/queries/dashboard_queries.py).

**Historical Runs** (top of tab) uses [`historical_run_stacks_by_period`](../services/mailback/manifest/dashboard_store.py) with shared period buckets from [`analytics/period_buckets.py`](../services/mailback/analytics/period_buckets.py). **Select Run Log** defaults to the newest **successful** run with scan data. **Registrar** pills filter the selected run.

### Local Catalog tab

- **Input:** `reports.db`.
- **Code:** [`dashboard_queries.py`](../services/mailback/queries/dashboard_queries.py) via [`catalog_filters`](../services/mailback/queries/dashboard_queries.py); chart aggregation in [`analytics/report_frequency.py`](../services/mailback/analytics/report_frequency.py) and [`analytics/report_chart_colors.py`](../services/mailback/analytics/report_chart_colors.py).

| Query | Data source |
|-------|-------------|
| KPI cards (Total, CAMS, KFintech, Failed), report mix pies, mail-received frequency | `reports` VIEW |

### Command Center tab

- Combines latest Lambda run manifest metrics, aggregate Lambda file outcomes, and local catalog health from `reports.db` ([`pipeline_health.py`](../services/mailback/use_cases/pipeline_health.py)).

Run-level history (Lambda tab) still reads `_runs/*.json` from disk. SQLite `pipeline_runs` / `run_messages` / `run_files` mirror run outcomes for SQL queries without storing S3 keys or manifest paths.

After successful local **Refresh**, [`record_local_pipeline_run`](../services/mailback/storage/normalized_store.py) writes a `pipeline_runs` row with `source='local'` and junction rows for messages touched in that sync.

---

## Use-case layer

Streamlit should call these instead of embedding pipeline or SQL logic.

| Module | Responsibility |
|--------|----------------|
| [`run_local_sync.py`](../services/mailback/use_cases/run_local_sync.py) | Run Sync + Extract; return summary + `stage_results`; persist failed local manifest on error |
| [`get_lambda_run_history.py`](../services/mailback/use_cases/get_lambda_run_history.py) | Load manifest directory; `filter_to_run`, registrar filter, KPI helpers |
| [`pipeline_health.py`](../services/mailback/use_cases/pipeline_health.py) | Command Center aggregate health metrics |
| [`get_email_preview_rows.py`](../services/mailback/use_cases/get_email_preview_rows.py) | Email Inspector tab rows (Lambda + local), category filters |
| [`get_gmail_message_inspector.py`](../services/mailback/use_cases/get_gmail_message_inspector.py) | On-demand Gmail fetch for inspector |
| [`gmail_links.py`](../services/mailback/gmail_links.py) | Gmail verify/search deep links |

UI building blocks: [`styles.py`](../apps/streamlit/mailback_dashboard/styles.py), [`components.py`](../apps/streamlit/mailback_dashboard/components.py), shared filters in [`mailback/filters.py`](../apps/streamlit/mailback_dashboard/mailback/filters.py), tab modules under [`mailback/`](../apps/streamlit/mailback_dashboard/mailback/). See [Mailback Dashboard README](../apps/streamlit/mailback_dashboard/README.md).

---

## How to run tests

Use the project virtualenv:

```bash
source .venv/bin/activate
.venv/bin/python -m pytest tests/services/mailback/ tests/apps/streamlit/test_run_manifest_store.py -q
```

Coverage highlights:

- Manifest parsing: `test_run_manifest.py`, `test_failed_run_manifest.py`
- Dashboard SQL: `test_dashboard_queries.py`
- Email preview + inspector: `test_get_email_preview_rows.py`, `test_get_gmail_message_inspector.py`, `test_gmail_links.py`
- Normalized store idempotency: `test_normalized_store.py`
- Schema migrations: `test_reports_migrations.py`
- Lambda history helpers: `test_get_lambda_run_history.py`

Tests use `tmp_path` for SQLite and manifest directories; failure-path tests should not write into `data/mailback_aws/_runs/`.

---

## See also

- [Improvements.md](../Improvements.md) — incremental refactor plan
- [aws_mailback_runbook.md](aws_mailback_runbook.md) — S3 layout, Lambda env, local sync commands
- [AWS-Lambda-Service README](../services/AWS-Lambda-Service/README.md) — handler entry point
