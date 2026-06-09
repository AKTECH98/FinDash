# Data Flow

End-to-end lifecycle from registrar email to broker dashboard.

## Overview

```mermaid
sequenceDiagram
    participant Gmail
    participant Lambda
    participant S3
    participant Local as LocalPipeline
    participant Reports as reports.db
    participant Ingest as WarehouseIngestion
    participant WH as warehouse.db
    participant ETL as BackendETL
    participant API as FastAPI
    participant UI as Next.js

    Gmail->>Lambda: Registrar report emails
    Lambda->>S3: Upload ZIP + run manifest
    S3->>Local: S3 sync
    Local->>Reports: Extract ZIP, update messages
    Reports->>Ingest: Extracted CSV/DBF files
    Ingest->>WH: Load unified schema
    Reports->>ETL: Alternative ETL path
    ETL->>WH: Parse and upsert
    WH->>API: Read-only SQL queries
    API->>UI: JSON REST responses
```

## Stage 1 — Mailback (Gmail → reports.db)

1. **Lambda** searches Gmail for CAMS/KFintech mailback emails
2. Downloads password-protected ZIPs to **S3** (`delivered_reports/`)
3. Writes per-run JSON manifest to S3 (`_runs/`)
4. **Local pipeline** syncs new S3 objects
5. **Extract** decrypts ZIPs, records file paths in `message_files`
6. Updates `messages`, `report_metadata`, `pipeline_runs` tables

**Output:** `data/mailback_aws/reports.db` (or `sample-data/mailback_aws/reports.db` in this repo)

## Stage 2 — Warehouse ingestion (extracts → warehouse.db)

1. Reads extracted CAMS DBF and KFintech CSV from `downloads/`
2. Maps registrar-specific columns to unified schema (see column mapping docs)
3. Upserts into `scheme_master`, `client_master`, `portfolios`, `transactions`, etc.
4. Tracks ingested files in `etl_ingested_files` ledger

**Output:** `data/ingestion/warehouse.db`

## Stage 3 — Backend ETL (alternative path)

`backend.etl.run_etl` can also read extracted files from `mailback_aws/downloads/` and populate `warehouse.db` directly. Used when warehouse ingestion pipeline has not run.

## Stage 4 — API serving

FastAPI routers query `warehouse.db` with:
- **Registrar filter** — `CAMS`, `KFINTECH`, or `ALL`
- **ARN filter** — specific broker code or `ALL`
- **Latest portfolio predicate** — `MAX(report_date)` per folio/scheme

## Stage 5 — Frontend display

Next.js pages fetch JSON from the API via SWR. `ArnContext` appends `?arn=` to every request. Components render tables (clients, transactions) and charts (AUM, overview KPIs).

## Demo data path (this public repo)

```
scripts/seed_sample_data.py
  → sample-data/ingestion/warehouse.db
  → sample-data/mailback_aws/reports.db
ln -sf sample-data data
  → Backend-API reads via FINDASH_DATA_ROOT=../data
  → Broker-Frontend reads via API
```

No Gmail, S3, or ZIP extraction required for the showcase demo.

## Related docs

- [system-design.md](system-design.md) — component architecture
- [mailback_architecture.md](../Finance-Data-Platform/docs/mailback_architecture.md) — mailback detail
- [warehouse_ingestion.md](../Finance-Data-Platform/docs/warehouse_ingestion.md) — ingestion detail
- [data-ingestion.md](../Backend-API/docs/data-ingestion.md) — ETL parsers
