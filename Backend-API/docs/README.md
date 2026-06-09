# FinDash API documentation

> **Showcase docs:** Start at [../../docs/README.md](../../docs/README.md) for the full index and [../../docs/system-design.md](../../docs/system-design.md) for system design.

Documentation for the **Financial Dashboard backend** (FastAPI + warehouse ETL).

## Quick links

| Action | Command / URL |
|--------|----------------|
| Start API | `./scripts/start.sh` |
| Run ETL | `PYTHONPATH=. python -m backend.etl.run_etl` |
| API | http://localhost:8000 |
| Interactive API docs | http://localhost:8000/api/docs |

## What this repo includes

- FastAPI REST API (`backend/api/`)
- Warehouse ETL for CAMS DBF + KFintech CSV (`backend/etl/`)
- SQLite warehouse (path via `WAREHOUSE_DB_PATH`, schema in `database/warehouse_schema.sql`)
- Global **multi-ARN** filtering (`broker_code`) on API endpoints
- Per-endpoint **registrar** filter (CAMS / KFintech / All)

The **Next.js frontend** lives in `Broker-Frontend/` in the same monorepo and connects via HTTP (`NEXT_PUBLIC_API_URL`).

## Documentation index

| Document | Description |
|----------|-------------|
| [architecture.md](architecture.md) | System components, data flow, module map |
| [api-reference.md](api-reference.md) | Every REST endpoint and query parameter |
| [database.md](database.md) | Warehouse tables, keys, indexes |
| [data-ingestion.md](data-ingestion.md) | ETL input, parsers, broker_code, re-runs |
| [multi-arn.md](multi-arn.md) | ARN filtering end-to-end (ETL → API) |
| [development.md](development.md) | Setup, verify checklist, troubleshooting |
| [branches.md](branches.md) | Branch history and mailback file sourcing |
