# FinDash

End-to-end financial dashboard for Indian mutual-fund distributor (MFD) broker data from **CAMS** and **KFintech** registrars.

## The Story

**Situation:** Mutual fund distributors receive CAMS and KFintech broker reports as password-protected Gmail ZIPs — different formats, multiple ARN codes, and no unified analytics view.

**Task:** Build an end-to-end data platform with automated ingestion, a normalized warehouse, a REST API, and a broker-facing dashboard with multi-ARN filtering.

**Action:** Designed an AWS Lambda mailback pipeline (Gmail → S3 → local extract); built warehouse ingestion for CAMS DBF and KFintech CSV; exposed FastAPI endpoints for clients, transactions, AUM, and portfolio; shipped a Next.js dashboard with SWR, TanStack Table, and Recharts; wrote 60+ pytest cases and operational Streamlit dashboards.

**Result:** A unified broker dashboard replacing manual ZIP handling, with multi-ARN and registrar filtering, full documentation, and a runnable sample-data demo for local evaluation.

---

## Repository Overview

This **public monorepo** contains three projects that share runtime data via SQLite files under `sample-data/`:

| Folder | Role |
|--------|------|
| [`Finance-Data-Platform/`](Finance-Data-Platform/) | Mailback + warehouse ingestion pipelines, Streamlit ops dashboards |
| [`Backend-API/`](Backend-API/) | FastAPI REST API + warehouse ETL |
| [`Broker-Frontend/`](Broker-Frontend/) | Next.js broker dashboard |
| [`docs/`](docs/) | Central documentation hub (start here) |
| [`sample-data/`](sample-data/) | Synthetic demo SQLite databases |

See [`docs/system-design.md`](docs/system-design.md) for the full architecture and [`docs/tech-stack.md`](docs/tech-stack.md) for technology choices.

---

## Quick Start

```bash
git clone <public-repo-url> && cd FinDash-Public
python3 scripts/seed_sample_data.py
ln -sf sample-data data

# Terminal 1 — API
cd Backend-API && python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt && cp .env.example .env && ./scripts/start.sh

# Terminal 2 — Dashboard
cd Broker-Frontend && npm install && cp .env.example .env.local && npm run dev
```

| Service | URL |
|---------|-----|
| Dashboard | http://localhost:3000 |
| API + OpenAPI | http://localhost:8000/api/docs |

Full setup (Streamlit, troubleshooting): [`docs/getting-started.md`](docs/getting-started.md)

---

## Documentation

Start at **[`docs/README.md`](docs/README.md)** — the single entry point for all documentation.

| Doc | Description |
|-----|-------------|
| [System design](docs/system-design.md) | End-to-end architecture |
| [Getting started](docs/getting-started.md) | Installation and demo walkthrough |
| [API reference](Backend-API/docs/api-reference.md) | REST endpoints |

---

## Disclaimer

This repository ships **synthetic sample data only**. Production mailback pipelines require private AWS, Gmail OAuth, and registrar ZIP credentials — not included here.

---

## License

[MIT](LICENSE)
