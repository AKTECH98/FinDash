# AWS Mailback runbook

Quick reference for operating mailback on **Lambda + S3** (`ap-south-1`). Full setup and troubleshooting: [aws_lambda_setup_guide.md](aws_lambda_setup_guide.md).

## S3 layout

| Key | Purpose |
|-----|---------|
| `config/token.json` | Gmail OAuth (from `config/tokens/gmail.json`) |
| `delivered_reports/<origin>/<file>.zip` | Downloaded report ZIPs |
| `delivered_reports/.../<file>.zip.meta.json` | Per-ZIP metadata sidecar (message id, CAMS/KFintech fields) |
| `delivered_reports/_runs/<run_id>.json` | Per-run summary manifest (`run_id` stem, counters + per-email/file rows); success or failure payload |

`database/reports.db` on S3 is **deprecated** (no longer written by Lambda). Local `data/mailback_aws/reports.db` is filled when you run local extract.

## Lambda

| Setting | Value |
|---------|--------|
| Handler | `lambda_function.lambda_handler` |
| Runtime | Python 3.11, x86_64 |
| Timeout | 5 minutes |
| Layers | **None** (use fat zip) |
| Code | `dist/mailback-lambda-fat.zip` from `./scripts/package_lambda_linux.sh` |

### Environment variables

| Variable | Required |
|----------|----------|
| `S3_BUCKET_NAME` | Yes |
| `GMAIL_QUERY` | Yes |
| `ZIP_PASSWORDS` | No on Lambda (set in `config/.env` for **local** extract only) |
| `GMAIL_DATE_FROM` / `GMAIL_DATE_TO` | No (default: yesterday through today UTC) |
| `GMAIL_MAX_RESULTS` | No |
| `MAILBACK_LOG_LEVEL` | No |
| `S3_RUNS_PREFIX` | No (default `_runs/` under `delivered_reports/`) |

`MAILBACK_DOWNLOAD_DIR` defaults to `/tmp/downloads` and `MAILBACK_DB_PATH` to `/tmp/reports.db` in [`lambda_function.py`](../services/AWS-Lambda-Service/lambda_function.py) (writable `/tmp` only; `/var/task` is read-only).

**Lambda behavior:** lists existing S3 keys, skips Gmail/CDN download when the ZIP key already exists, uploads only new ZIPs and `.zip.meta.json` sidecars (ZIP-only policy — non-ZIP attachments and HTML/PDF link responses are rejected at download). Writes run summary to S3 and returns JSON metrics.

**Provider download paths**

| Origin | S3 prefix | How the file is obtained |
|--------|-----------|---------------------------|
| **KFINTECH** | `delivered_reports/KFINTECH/` | Email **Click Here** link first (`scdelivery.kfintech.com`); ZIP attachments only if no link. Saved as `<id>_click_here_report.zip`. |
| **CAMS** | `delivered_reports/CAMS/` | ZIP attachments or heuristic body links; else metadata **DownloadURL** or **Click Here** in the mailback HTML table. |

KFintech inline images must not replace the report Click Here link. Older S3 objects without a `.zip` suffix are still extracted locally via ZIP header detection after sync.

### Run summary metrics

| Field | Meaning |
|-------|---------|
| `gmail_fetched` | Gmail messages searched and loaded |
| `emails_with_files` | Messages with at least one downloadable spec |
| `files_matched` | File work items queued |
| `downloaded_new` | New files downloaded this run (not S3 skip) |
| `skipped_s3` | Files already on S3 (catalog skip) |
| `failed` | Download failures |
| `uploaded_zips` / `uploaded_sidecars` | New objects uploaded this run |

Check the Lambda **Test** response body, CloudWatch log line `run_summary`, or the newest `s3://BUCKET/delivered_reports/_runs/<timestamp>.json`.

After Lambda runs, use `./scripts/sync_downloads.sh` (or `sync_dashboard.sh`) with `ZIP_PASSWORDS` in `config/.env` to pull **new** files from S3 (skips files already on disk), extract locally, and populate `reports.db` from sidecars.

### Local extract failures

If unzip fails, `reports.db` still gets a row: `download_status = failed` and `download_error` set (e.g. `wrong_password: …`, `not_zip: …`, `non_zip_attachment: …`). Check **Email Preview → Failed** in the dashboard. Failed ZIPs remain on disk under `data/mailback_aws/downloads/` so a later Refresh can retry after fixing passwords.

| `download_error` prefix | Typical cause |
|-------------------------|---------------|
| `wrong_password` | `ZIP_PASSWORDS` in `config/.env` missing the registrar password |
| `not_zip` | CDN returned HTML or a PDF saved with a `.zip` name |
| `non_zip_attachment` | CAMS `.xls` or other non-ZIP file synced before ZIP-only policy |
| `corrupt` | Damaged archive |

### Lambda invocation flow

```mermaid
flowchart LR
  catalog[S3Catalog list keys]
  pipeline[Gmail ProcessStage]
  tmp[("/tmp/downloads")]
  S3files[(S3 delivered_reports/)]
  upload[upload_if_absent]
  catalog --> pipeline
  pipeline --> tmp
  tmp --> upload
  upload --> S3files
```

1. `S3Catalog.load()` — existing object keys under `delivered_reports/`
2. `build_lambda_pipeline()` — Gmail search; skip/download; write sidecars
3. `upload_download_tree` — upload only keys not already in catalog
4. `save_to_s3` — write manifest to `delivered_reports/_runs/`

## Schedule

Daily **8:00 AM IST** (02:30 UTC):

```text
cron(30 2 * * ? *)
```

EventBridge → Lambda. Prefer **maximum concurrency 1**.

## Deploy code changes

```bash
./scripts/package_lambda_linux.sh
```

Upload `dist/mailback-lambda-fat.zip` in the Lambda console.

## Local sync + dashboard

**Prerequisites:** [AWS CLI](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html), `aws configure`, bucket read access.

1. Add to `config/.env`:

```bash
S3_BUCKET_NAME=your-bucket-name
ZIP_PASSWORDS=your-passwords
```

2. Run:

```bash
./scripts/sync_downloads.sh          # S3 sync + extract ZIPs + remove local ZIPs
./scripts/sync_dashboard.sh          # same, then Streamlit
./scripts/sync_dashboard.sh --no-ui  # sync + extract only (no UI)
```

Pulls new objects under `delivered_reports/` into `data/mailback_aws/downloads/` (skips files that already exist locally). Downloads timestamped run manifests under `delivered_reports/_runs/*.json` into `data/mailback_aws/_runs/` (skips keys already local; legacy `latest.json` is ignored). Extract reads `.zip.meta.json` into `reports.db`, then unzips and deletes local `.zip` files.

### Streamlit dashboard

Four tabs — see [Mailback Dashboard README](../apps/streamlit/mailback_dashboard/README.md):

| Tab | Data | Highlights |
|-----|------|------------|
| **Command Center** | Latest manifest + aggregate Lambda/local health | Outcome donut, pipeline health rings |
| **Lambda runs** | `data/mailback_aws/_runs/*.json` | Historical Runs (period filter), Select Run Log, KPIs, funnel, classification |
| **Local Catalog** | `reports.db` | Overview KPIs (incl. Failed), report mix pies, download frequency with period filter |
| **Email Inspector** | Manifests + `reports.db` | Category tabs, row inspector, live Gmail fetch |

Workflow: run Lambda → sync manifests (`./scripts/sync_dashboard.sh` or dashboard **Refresh**) → review on **Lambda runs** / **Command Center**; **Refresh** also populates SQLite for **Local Catalog**. Files with `"source": "local"` in `_runs/` are failed local pipeline snapshots, not successful Lambda logs.

KPI/funnel definitions: [`apps/streamlit/mailback_dashboard/README.md`](../apps/streamlit/mailback_dashboard/README.md). Schema and query paths: [mailback_architecture.md](mailback_architecture.md).

Lambda must have run at least once for manifests to exist on S3.

## IAM

**Lambda role** (`MailbackExecutionRole`): attach `AWSLambdaBasicExecutionRole` plus an inline policy with **two statements**:

| Statement | Resource | Actions |
|-----------|----------|---------|
| Bucket | `arn:aws:s3:::BUCKET` | `s3:ListBucket` |
| Objects | `arn:aws:s3:::BUCKET/*` | `s3:GetObject`, `s3:PutObject`, `s3:DeleteObject` |

Full JSON: [setup guide — Step 2](aws_lambda_setup_guide.md#step-2--iam-role).

**Local sync user:** `s3:ListBucket` on `arn:aws:s3:::BUCKET` and `s3:GetObject` on `arn:aws:s3:::BUCKET/*`.

## Issues (short)

| Error | See |
|-------|-----|
| `AccessDenied` on `ListObjectsV2` / `s3:ListBucket` | Add `s3:ListBucket` on `arn:aws:s3:::BUCKET` (not `BUCKET/*`) to the Lambda role — [Step 2](aws_lambda_setup_guide.md#step-2--iam-role) |
| Import / `cffi` / `GLIBC` | [setup guide — layers vs fat zip](aws_lambda_setup_guide.md#why-we-shifted-from-layers-to-fat-zip) |
| `near "ON": syntax error` | Fixed in code (old SQLite on Lambda); redeploy fat zip |
| `dotenv` | Optional on Lambda; set env vars in console |
| Gmail auth / `invalid_grant` | `python scripts/refresh_gmail_token.py --s3` or `--oauth --upload` |
