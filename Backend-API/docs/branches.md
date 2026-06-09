# Branches and repository scope

This **backend repo** was split from the monolithic Financial-Dashboard project on the **`vibe` branch**. The **frontend** (Next.js) lives in a separate repository (`frontend-repo/` in the monorepo).

## This repo

**Purpose:** Broker financial dashboard API (FinDash) with unified CAMS + KFintech warehouse and multi-ARN filtering.

**Key paths:**

- Application: `backend/api/`, `backend/etl/`
- Schema: `database/warehouse_schema.sql`, `database/reports_schema.sql`
- Runtime data: configured separately via `WAREHOUSE_DB_PATH` and mailback extract paths
- Start: `./scripts/start.sh`

## Getting mailback files

```
data/mailback_aws/downloads/CAMS/extracted/*.dbf
data/mailback_aws/downloads/KFINTECH/extracted/*.csv
```

See [data-ingestion.md](data-ingestion.md).
