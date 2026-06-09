# Scripts

Helpers to run **local** mailback work (S3 sync, extract, dashboard) and **build** the AWS Lambda deployment zip. Lambda handler and deps live in [`services/AWS-Lambda-Service/`](../services/AWS-Lambda-Service/).

---

## AWS Lambda

### `package_lambda_linux.sh`

**What it does:** Builds `dist/mailback-lambda-fat.zip` for AWS Lambda: Linux wheels from [`services/AWS-Lambda-Service/requirements.txt`](../services/AWS-Lambda-Service/requirements.txt), plus `lambda_function.py` and a **lean** `services/mailback/` tree (omits extractor, local stages, `report_database.py`, `sidecar_ingest.py`), plus `shared/` and `databases/`.

**Requires:** Python 3.11+ and pip on your machine.

**Usage:**

```bash
./scripts/package_lambda_linux.sh
```

Upload the zip in Lambda. Handler: `lambda_function.lambda_handler`. **No layers.**

---

## Shell scripts (local)

### `load_mailback_env.sh`

**What it does:** Loads a subset of variables from `config/.env` into the shell — only S3 and path settings (`S3_BUCKET_NAME`, `MAILBACK_S3_BUCKET`, `MAILBACK_DB_PATH`, `MAILBACK_DOWNLOAD_DIR`). It does not load `GMAIL_QUERY` or `ZIP_PASSWORDS`.

**Used by:** `sync_downloads.sh` (sourced before running Python).

**Usage:**

```bash
source scripts/load_mailback_env.sh
_load_mailback_env /path/to/repo/root
```

---

### `sync_downloads.sh`

**What it does:** Runs the **local pipeline** (S3 sync + ZIP extract): pulls new files from `delivered_reports/` in S3 (skips files already on disk), downloads timestamped run manifests to `data/mailback_aws/_runs/`, extracts password-protected ZIPs, ingests `.zip.meta.json` into local `reports.db`, deletes local `.zip` files after successful extract. On extract failure, writes `messages.download_status = failed` and `download_error` (visible in dashboard **Email Preview → Failed**). Equivalent to `python scripts/run_mailback.py`.

**Requires:** `config/.env` with `S3_BUCKET_NAME` and `ZIP_PASSWORDS`; active venv with project dependencies.

**Usage:**

```bash
./scripts/sync_downloads.sh
```

---

### `sync_dashboard.sh`

**What it does:** Runs `sync_downloads.sh`, then starts the Streamlit mailback dashboard. Pass `--no-ui` to sync and extract only (no browser UI). Use the dashboard **Refresh** button to re-run sync + extract; Lambda runs tab loads timestamped manifests from `data/mailback_aws/_runs/` (newest run selected by default).

**Usage:**

```bash
./scripts/sync_dashboard.sh
./scripts/sync_dashboard.sh --no-ui
```

---

## Python scripts (local)

### `run_mailback.py`

**What it does:** Entry point for the **local** mailback pipeline (`build_local_pipeline()`): `SyncFromS3Stage` → `ExtractStage`. Same behavior as `sync_downloads.sh` but invoked directly with Python.

**Requires:** Repo root on `PYTHONPATH`; `config/.env` loaded via `services.mailback.config`.

**Usage:**

```bash
python scripts/run_mailback.py
```

---

### `sync_and_extract.py`

**What it does:** Runs **only** the extract step (`ExtractStage`) — useful if files are already on disk and you only need to unzip and update `reports.db`. Does not pull from S3.

**Requires:** `ZIP_PASSWORDS` in environment or `config/.env` (via dotenv when mailback config loads).

**Usage:**

```bash
python scripts/sync_and_extract.py
python scripts/sync_and_extract.py --dry-run   # list ZIP paths only
```

---

### `refresh_gmail_token.py`

**What it does:** Refreshes the Gmail OAuth token for **local** (`config/tokens/gmail.json`) and/or **Lambda** (`s3://$S3_BUCKET_NAME/config/token.json`). Use when Lambda returns auth errors (`invalid_grant`, invalid credentials, missing token on S3).

**Requires:** `config/.env` with `S3_BUCKET_NAME` for `--s3` / `--upload`; `config/client_secret*.json` for `--oauth`; AWS credentials with S3 read/write on the bucket.

**Usage:**

```bash
python scripts/refresh_gmail_token.py --s3
python scripts/refresh_gmail_token.py --local --upload
python scripts/refresh_gmail_token.py --oauth --upload
```

---

### `download_url.py`

**What it does:** One-off download of a single report URL (KFintech/CAMS link) into `data/mailback_aws/downloads/` with a custom filename prefix. For manual testing, not the main pipeline.

**Usage:**

```bash
python scripts/download_url.py 'https://scdelivery.kfintech.com/...'
python scripts/download_url.py 'https://...' --prefix mytest
```

For manual URL tests use `download_url.py` above; production KFintech parsing lives in `services/mailback/gmail/kfintech.py`.

---

### `fetch_gmail_messages.py`

**What it does:** Debug a single pipeline `message_id` via the Gmail API. Fetches the seed message, RFC822 Message-ID matches, and optionally all messages in the same thread. Uses **local** OAuth (`config/tokens/gmail.json`; ignores `S3_BUCKET_NAME`).

**Usage:**

```bash
python scripts/fetch_gmail_messages.py <gmail_message_id>
python scripts/fetch_gmail_messages.py <gmail_message_id> --json
python scripts/fetch_gmail_messages.py <gmail_message_id> --no-thread
```

---

### `backfill_gmail_preview_metadata.py`

**What it does:** One-time repair of Gmail verification fields on existing `reports.db` rows (`gmail_thread_id`, `gmail_sender`, `snippet`, `rfc822_message_id`). Uses local OAuth. Safe COALESCE updates (does not overwrite non-empty values).

**Usage:**

```bash
python scripts/backfill_gmail_preview_metadata.py --dry-run
python scripts/backfill_gmail_preview_metadata.py
python scripts/backfill_gmail_preview_metadata.py --limit 50 --db-path data/mailback_aws/reports.db
```

---

### `prune_mailback_runs.py`

**What it does:** Removes redundant Lambda `pipeline_runs` that share the same set of `message_id`s (keeps the run with the latest `finished_at`). Local pipeline runs are never pruned. Dry-run by default.

**Usage:**

```bash
python scripts/prune_mailback_runs.py
python scripts/prune_mailback_runs.py --apply
python scripts/prune_mailback_runs.py --db data/mailback_aws/reports.db --apply
```

---

### `migrate_reports_db_phase3.py`

**What it does:** One-time migration from legacy `mailback_*` mirror tables to Phase 3 (`pipeline_runs`, `run_messages`, `run_files`). Creates a `.pre-phase3.bak` backup by default.

**Usage:**

```bash
python scripts/migrate_reports_db_phase3.py --dry-run
python scripts/migrate_reports_db_phase3.py
python scripts/migrate_reports_db_phase3.py --db-path data/mailback_aws/reports.db
```

---

### `verify_reports_db.py`

**What it does:** Checks that `reports.db` uses Phase 3 schema (`reports` is a **VIEW**; `pipeline_runs` present; no `mailback_*` tables).

**Usage:**

```bash
python scripts/verify_reports_db.py
python scripts/verify_reports_db.py --db-path data/mailback_aws/reports.db
```

---

## Quick reference

| Goal | Command |
|------|---------|
| Build Lambda zip | `./scripts/package_lambda_linux.sh` |
| Sync from S3 + extract locally | `./scripts/sync_downloads.sh` or `python scripts/run_mailback.py` |
| Sync + open dashboard | `./scripts/sync_dashboard.sh` |
| Extract ZIPs only | `python scripts/sync_and_extract.py` |
| Refresh Gmail token (Lambda S3) | `python scripts/refresh_gmail_token.py --s3` |
| Re-auth Gmail + upload to S3 | `python scripts/refresh_gmail_token.py --oauth --upload` |
| Test one download URL | `python scripts/download_url.py '<url>'` |
| Debug Gmail message by id | `python scripts/fetch_gmail_messages.py '<message_id>'` |
| Backfill Gmail metadata in reports.db | `python scripts/backfill_gmail_preview_metadata.py` |
| Prune duplicate Lambda pipeline runs | `python scripts/prune_mailback_runs.py --apply` |
| Migrate reports.db to Phase 3 | `python scripts/migrate_reports_db_phase3.py` |
| Verify reports.db schema | `python scripts/verify_reports_db.py` |

