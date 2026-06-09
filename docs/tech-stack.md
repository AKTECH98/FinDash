# Tech Stack

Layer-by-layer technology choices in the FinDash monorepo.

## Overview

| Layer | Technologies |
|-------|-------------|
| Data ingestion | Python, boto3, Gmail API, AWS Lambda, pyzipper |
| Warehouse | SQLite, pandas, dbfread |
| API | FastAPI, uvicorn, python-dotenv |
| Ops UI | Streamlit, plotly |
| Dashboard UI | Next.js 16, React 19, TypeScript, Tailwind CSS 4 |
| Data fetching | SWR |
| Tables / charts | TanStack Table, Recharts |
| Testing | pytest (60+ tests in Finance-Data-Platform) |

## Finance-Data-Platform

| Choice | Rationale |
|--------|-----------|
| **Python 3.11+** | Ecosystem for financial data parsing (pandas, dbfread) |
| **SQLite** | Zero-ops local warehouse; sufficient for single-broker scale |
| **AWS Lambda + S3** | Serverless mailback downloads; no always-on Gmail poller |
| **Streamlit** | Fast internal ops dashboards without frontend build step |
| **Normalized mailback schema** | `messages` + `report_metadata` tables with `reports` VIEW for backward compatibility |

## Backend-API

| Choice | Rationale |
|--------|-----------|
| **FastAPI** | Auto-generated OpenAPI docs; typed Python; async-ready |
| **Read-only SQLite URI** | API queries use `?mode=ro` to prevent accidental writes |
| **Separate ETL module** | `backend.etl.run_etl` can run independently of the API server |
| **Global ARN filter** | `arn_filter()` helper applied consistently across all routers |

## Broker-Frontend

| Choice | Rationale |
|--------|-----------|
| **Next.js App Router** | File-based routing for dashboard pages |
| **SWR** | Client-side caching and revalidation for API data |
| **TanStack Table** | Sortable, paginated transaction and client tables |
| **Recharts** | AUM growth and overview charts |
| **Context-based ARN** | `ArnContext` propagates broker selection without prop drilling |

## Shared conventions

- **FINDASH_DATA_ROOT** — single env var resolves all data paths across Python projects
- **Registrar-aware schema** — every warehouse table includes `registrar` (`CAMS` | `KFINTECH`)
- **broker_code** — ARN string used for multi-broker filtering end-to-end

## What this repo does not include

| Excluded | Reason |
|----------|--------|
| PostgreSQL / cloud DB | Local-first design; SQLite sufficient for demo and single-broker use |
| Docker / Kubernetes | Kept simple for portfolio evaluation; add if deploying to production |
| Authentication | Internal broker tool; auth layer not implemented in showcase |
