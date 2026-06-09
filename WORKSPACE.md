# FinDash workspace layout

This is a **public monorepo** grouping three projects that share runtime data via the filesystem. Full documentation lives at [`docs/README.md`](docs/README.md).

```
FinDash-Public/
├── Finance-Data-Platform/   # Mailback + ingestion pipelines
├── Backend-API/             # FastAPI + warehouse ETL
├── Broker-Frontend/         # Next.js dashboard
├── docs/                    # Central documentation hub
├── sample-data/             # Synthetic demo databases (committed)
├── scripts/                 # seed_sample_data.py
└── WORKSPACE.md             # This file
```

## Shared data folder

Runtime SQLite files live under `sample-data/`. For local development, symlink so existing `.env.example` paths work:

```bash
ln -sf sample-data data
```

| Path | Writer | Reader |
|------|--------|--------|
| `sample-data/mailback_aws/reports.db` | Finance-Data-Platform | Backend-API ETL |
| `sample-data/ingestion/warehouse.db` | Finance-Data-Platform ingestion | Backend-API, Broker-Frontend (via HTTP) |

Each Python project sets `FINDASH_DATA_ROOT=../data` in its env file. No source code is shared between repos — only the data directory.

## Per-project setup

```bash
# Finance-Data-Platform
cd Finance-Data-Platform && python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp config/.env.example config/.env

# Backend-API
cd Backend-API && python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env

# Broker-Frontend
cd Broker-Frontend && npm install
cp .env.example .env.local
```

See [`docs/getting-started.md`](docs/getting-started.md) for the full walkthrough.
