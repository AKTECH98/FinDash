# Mailback service

CAMS and KFintech mailback: **Lambda** downloads to S3; **local** syncs, extracts, and stores in SQLite.

**Parent:** [Repository README](../../README.md) · **Architecture:** [mailback_architecture.md](../../docs/mailback_architecture.md) · **UI:** [Mailback Dashboard](../../apps/streamlit/mailback_dashboard/README.md) · **AWS:** [Runbook](../../docs/aws_mailback_runbook.md) · [Setup guide](../../docs/aws_lambda_setup_guide.md)

## Pipelines

| Environment | Entry | Stages |
|-------------|-------|--------|
| **Lambda** | `build_lambda_pipeline()` | [`ProcessStage`](pipeline/stages/process_stage.py) via [`lambda_stages.py`](pipeline/stages/lambda_stages.py) |
| **Local** | `build_local_pipeline()` / `build_pipeline()` | [`SyncFromS3Stage`](pipeline/stages/sync_from_s3_stage.py) → [`ExtractStage`](pipeline/stages/extract_stage.py) |

```mermaid
flowchart TB
  subgraph lambda [Lambda]
    L1[S3Catalog]
    L2[ProcessStage]
    L3[upload_if_absent + run manifest]
    L1 --> L2 --> L3
  end
  subgraph local [Local]
    S1[SyncFromS3Stage]
    S2[ExtractStage]
    S1 --> S2
  end
  S3[(S3)]
  db[(reports.db)]
  lambda --> S3
  S3 --> local
  S2 --> db
```

### Lambda

- List existing S3 keys ([`aws/s3_catalog.py`](aws/s3_catalog.py)); skip download when ZIP already stored.
- Gmail search + download to `/tmp/downloads`; write `.zip.meta.json` sidecars ([`storage/zip_sidecar.py`](storage/zip_sidecar.py)).
- Upload only new keys; persist run summary ([`aws/run_summary.py`](aws/run_summary.py)) to `delivered_reports/_runs/`.
- No SQLite, no ZIP extract on Lambda.

### Local

- Pull **new** objects from `delivered_reports/` (skip if file exists locally).
- Ingest sidecars into [`report_database.py`](storage/report_database.py); extract ZIPs; delete local `.zip` files after **successful** extract.
- On extract failure, [`record_extract_failure`](storage/sidecar_ingest.py) writes a `messages` row with `download_status = failed` and `download_error`. These appear in **Email Inspector → Failed**. Failed ZIPs stay on disk for retry after fixing `ZIP_PASSWORDS`.

### ZIP-only storage (Lambda)

- Gmail attachments must be `.zip` ([`gmail/downloadables.py`](gmail/downloadables.py)).
- After download, non-ZIP responses (HTML/PDF) are rejected ([`download/file_downloader.py`](download/file_downloader.py)).
- S3 upload only accepts `.zip` and `.zip.meta.json` ([`aws/s3_sync.py`](aws/s3_sync.py)).

## Key modules

| Area | Module | Role |
|------|--------|------|
| Gmail | [`gmail/`](gmail/) | Auth, search, `origin`, `kfintech`, `downloadables` |
| Download | [`download/`](download/) | HTTP download, atomic I/O, retries |
| Extract | [`extractor/`](extractor/) | Password ZIP extract (local only) |
| AWS | [`aws/`](aws/) | S3 catalog, sync, upload, run summary, token |
| Storage | [`storage/`](storage/) | SQLite, paths, sidecar ingest, [`normalized_store.py`](storage/normalized_store.py) |
| Pipeline | [`pipeline/`](pipeline/) | Stages, progress, eligibility |
| Analytics | [`analytics/`](analytics/) | Period buckets, frequency aggregation, chart color maps |
| Use cases | [`use_cases/`](use_cases/) | Dashboard reads, local sync, pipeline health, email preview |
| Dashboard queries | [`queries/`](queries/) | Filtered SQLite reads (`catalog_filters`, KPIs, pies, frequency) |
| Models | [`models/`](models/) | `RunManifest` envelope + `StageResult` |
| Manifest analytics | [`manifest/`](manifest/) | Flatten `_runs/*.json` into DataFrames for the Lambda tab |

## Database

Schema: [`databases/mailback/schema.sql`](../../databases/mailback/schema.sql). Details: [mailback_architecture.md](../../docs/mailback_architecture.md).

| Store | Written by | Read by |
|-------|------------|---------|
| **`messages` / `report_metadata` / `message_files`** | Local extract | `reports` VIEW; file paths via `v_local_email_files` |
| **`reports` (VIEW)** | Aggregated from canonical tables | Local Catalog tab (KPIs, pies, frequency) |
| **`pipeline_runs` / `run_messages` / `run_files`** | Manifest sync + local pipeline | Run history queries |

Verify schema: `python scripts/verify_reports_db.py`. Migrate legacy DBs: `python scripts/migrate_reports_db_phase3.py`.

## Run manifests (`_runs/*.json`)

Each Lambda invoke and local **Refresh** allocates a stable `run_id`. **Lambda** writes success or failure manifests to S3. **Local Refresh** writes a failed manifest to `data/mailback_aws/_runs/` only when the pipeline errors; successful Refresh does not add a manifest file.

## Run

```bash
python scripts/run_mailback.py
streamlit run apps/streamlit/mailback_dashboard/app.py
```

## Environment

[`config/.env.example`](../../config/.env.example)

## Tests

```bash
source .venv/bin/activate
python -m pytest tests/services/mailback/ tests/apps/streamlit/test_run_manifest_store.py -q
```
