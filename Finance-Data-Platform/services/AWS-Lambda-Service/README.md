# AWS Lambda Service (Mailback)

Lambda **handler** and deployment **dependencies** for the mailback Gmail-downloader (download `.zip` files to S3 only). Password-protected ZIP extraction runs **locally** via [`scripts/sync_downloads.sh`](../../scripts/sync_downloads.sh). Pipeline logic lives in [`../mailback`](../mailback).

## Contents

| File | Purpose |
|------|---------|
| [`lambda_function.py`](lambda_function.py) | Handler: catalog → Gmail download → upload → run manifest |
| [`requirements.txt`](requirements.txt) | Third-party packages bundled into the deployment zip |

## Build and deploy

From repo root, run the packaging script in [`scripts/`](../../scripts/):

```bash
./scripts/package_lambda_linux.sh
```

Upload `dist/mailback-lambda-fat.zip`. Handler: `lambda_function.lambda_handler`. Runtime: Python 3.11, x86_64. **No layers.**

## Environment variables (Lambda console)

| Variable | Required |
|----------|----------|
| `S3_BUCKET_NAME` | Yes |
| `GMAIL_QUERY` | Yes |
| `MAILBACK_LOG_LEVEL` | No (default `INFO`) |
| `S3_RUNS_PREFIX` | No (default `_runs/`) |

`MAILBACK_DOWNLOAD_DIR` defaults to `/tmp/downloads` and `MAILBACK_DB_PATH` to `/tmp/reports.db` in `lambda_function.py` (set before imports).

## Response body (success)

JSON with a `summary` object, for example:

```json
{
  "ok": true,
  "summary": {
    "gmail_fetched": 12,
    "emails_with_files": 4,
    "files_matched": 5,
    "downloaded_new": 2,
    "skipped_s3": 3,
    "failed": 0,
    "uploaded_total": 4,
    "uploaded_zips": 2,
    "uploaded_sidecars": 2,
    "started_at": "2025-05-22T02:30:00Z",
    "finished_at": "2025-05-22T02:31:15Z",
    "search_window": "...",
    "emails": [],
    "files": []
  }
}
```

The same payload is written to `s3://BUCKET/delivered_reports/_runs/<timestamp>.json`.

## Docs

- [Lambda invocation flow](../../docs/aws_lambda_setup_guide.md#lambda-invocation-flow)
- [Setup guide](../../docs/aws_lambda_setup_guide.md)
- [Runbook](../../docs/aws_mailback_runbook.md)
