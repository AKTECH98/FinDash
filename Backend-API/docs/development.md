# Development

Guide for running and debugging the FinDash **backend** API and ETL.

## Prerequisites

- Python 3.11+
- Runtime data paths configured in `.env` (see [data-ingestion.md](data-ingestion.md))
- Separate **frontend repo** for the dashboard UI (optional for API-only work)

## Initial setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Start API

```bash
chmod +x scripts/start.sh
./scripts/start.sh
```

## Run services manually

**API:**

```bash
PYTHONPATH=. uvicorn backend.api.main:app --reload --host 127.0.0.1 --port 8000
```

**ETL:**

```bash
PYTHONPATH=. python -m backend.etl.run_etl
PYTHONPATH=. python -m backend.etl.run_etl --dry-run
```

## Environment

| Variable | Default | Description |
|----------|---------|-------------|
| `WAREHOUSE_DB_PATH` | `data/warehouse.db` | SQLite warehouse (ETL + API) |
| `REPORTS_DB_PATH` | `data/mailback_aws/reports.db` | Mailback file metadata |
| `CORS_ORIGINS` | `http://localhost:3000,...` | Allowed frontend origins |

## Verification checklist

1. **ETL** — `PYTHONPATH=. python -m backend.etl.run_etl --dry-run`
2. **API health** — `curl http://127.0.0.1:8000/api/health`
3. **ARN filter** — `curl "http://127.0.0.1:8000/api/overview?arn=ALL"`
4. **Unit tests** — `PYTHONPATH=. pytest backend/etl/test_client_identity.py`

## Troubleshooting

### `ModuleNotFoundError: backend`

Run commands from **repo root** with `PYTHONPATH=.`.

### ETL and API use different databases

Both must share `WAREHOUSE_DB_PATH`. Default is `data/warehouse.db`.

See [README.md](README.md) for the full doc index.
