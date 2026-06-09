# Getting Started

Run the FinDash demo locally with synthetic sample data.

## Prerequisites

| Tool | Version |
|------|---------|
| Python | 3.11+ |
| Node.js | 18+ |
| npm | 9+ |

## 1. Clone and seed data

```bash
git clone <public-repo-url>
cd FinDash-Public
python3 scripts/seed_sample_data.py
ln -sf sample-data data
```

The seed script creates:
- `sample-data/ingestion/warehouse.db` — 5 clients, 3 schemes, 20 transactions
- `sample-data/mailback_aws/reports.db` — 3 demo mailback messages

Re-run anytime to reset: `python3 scripts/seed_sample_data.py`

## 2. Start the API

```bash
cd Backend-API
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
chmod +x scripts/start.sh
./scripts/start.sh
```

Verify: http://localhost:8000/api/docs

Quick API test:

```bash
curl "http://localhost:8000/api/overview?arn=ARN-111"
```

## 3. Start the dashboard

In a second terminal:

```bash
cd Broker-Frontend
npm install
cp .env.example .env.local
npm run dev
```

Open http://localhost:3000 — use the ARN selector to filter between `ARN-111` and `ARN-222`.

## 4. Optional — Streamlit ops dashboards

```bash
cd Finance-Data-Platform
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp config/.env.example config/.env

# Mailback dashboard
streamlit run apps/streamlit/mailback_dashboard/app.py

# Warehouse ingestion dashboard
streamlit run apps/streamlit/warehouse_ingestion_dashboard/app.py

# Unified command center
./scripts/run_unified_dashboard.sh
```

Streamlit dashboards read the same `reports.db` and `warehouse.db` via `FINDASH_DATA_ROOT=../data`.

## Environment variables

| Project | File | Key settings |
|---------|------|--------------|
| Backend-API | `.env` | `FINDASH_DATA_ROOT=../data`, `WAREHOUSE_DB_PATH`, `CORS_ORIGINS` |
| Broker-Frontend | `.env.local` | `NEXT_PUBLIC_API_URL=http://localhost:8000` |
| Finance-Data-Platform | `config/.env` | `FINDASH_DATA_ROOT=../data` (S3/Gmail vars needed only for production) |

## Troubleshooting

| Issue | Fix |
|-------|-----|
| API returns empty data | Re-run `python3 scripts/seed_sample_data.py` and confirm `ln -sf sample-data data` |
| CORS errors in browser | Ensure `CORS_ORIGINS` includes `http://localhost:3000` in `Backend-API/.env` |
| `warehouse.db` not found | Check `FINDASH_DATA_ROOT` points to monorepo root with `data/` symlink |
| Frontend can't reach API | Confirm API is running and `NEXT_PUBLIC_API_URL` matches |

More detail: [Backend-API development](../Backend-API/docs/development.md), [Broker-Frontend development](../Broker-Frontend/docs/development.md)
