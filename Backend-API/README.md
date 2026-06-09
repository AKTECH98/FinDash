# FinDash API — Financial Dashboard Backend

FastAPI REST API and warehouse ETL for CAMS + KFintech broker data.

Part of the **[FinDash public monorepo](../README.md)**. Pairs with **Broker-Frontend** in the same repo. Documentation hub: [`../docs/README.md`](../docs/README.md).

## Quick start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

chmod +x scripts/start.sh
./scripts/start.sh
```

| Service | URL |
|---------|-----|
| API | http://localhost:8000 |
| OpenAPI docs | http://localhost:8000/api/docs |

## Runtime data

Seed demo data from the monorepo root (`python3 scripts/seed_sample_data.py && ln -sf sample-data data`), then copy `.env.example` to `.env` — it sets `FINDASH_DATA_ROOT=../data`. See [docs/data-ingestion.md](docs/data-ingestion.md) and [../docs/getting-started.md](../docs/getting-started.md).

## ETL

After configuring data paths:

```bash
PYTHONPATH=. python -m backend.etl.run_etl
PYTHONPATH=. python -m backend.etl.run_etl --dry-run
```

## Environment

Copy `.env.example` to `.env` and set paths for your environment:

| Variable | Default | Description |
|----------|---------|-------------|
| `FINDASH_DATA_ROOT` | (unset → `data/` in repo) | Workspace sibling data folder, e.g. `../data` |
| `WAREHOUSE_DB_PATH` | `{data}/ingestion/warehouse.db` | SQLite warehouse (shared by ETL + API) |
| `REPORTS_DB_PATH` | `{data}/mailback_aws/reports.db` | Mailback file metadata |
| `CORS_ORIGINS` | `http://localhost:3000,...` | Allowed frontend origins |

## Project layout

```
├── backend/
│   ├── api/           # FastAPI REST API
│   └── etl/           # Warehouse ETL
├── database/          # SQL schemas
├── docs/              # Full documentation (start at docs/README.md)
├── scripts/start.sh
└── requirements.txt
```

## Documentation

Start here: **[docs/README.md](docs/README.md)**
