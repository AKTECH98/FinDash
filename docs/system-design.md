# FinDash System Design

Unified architecture for the FinDash public monorepo: three projects sharing SQLite runtime data under `FINDASH_DATA_ROOT`.

## Problem domain

Mutual fund distributors (MFDs) in India receive registrar broker reports from **CAMS** and **KFintech** as password-protected ZIP attachments in Gmail. Reports use different file formats (DBF, CSV), cover multiple **ARN** (broker) codes, and must be normalized before analytics.

FinDash automates ingestion, stores a unified warehouse, exposes a REST API, and serves a broker-facing Next.js dashboard.

## High-level architecture

```mermaid
flowchart TB
  subgraph ingestion [Finance-Data-Platform]
    Gmail[Gmail API]
    Lambda[AWS Lambda]
    S3[(S3 bucket)]
    LocalSync[Local S3 sync + extract]
    IngestionETL[Warehouse ingestion]
    Streamlit[Streamlit ops dashboards]
  end

  subgraph storage [Shared SQLite via FINDASH_DATA_ROOT]
    ReportsDB[(reports.db)]
    WarehouseDB[(warehouse.db)]
  end

  subgraph serving [Backend-API + Broker-Frontend]
    FastAPI[FastAPI :8000]
    ETL[backend.etl.run_etl]
    NextJS[Next.js :3000]
  end

  Gmail --> Lambda --> S3 --> LocalSync --> ReportsDB
  ReportsDB --> ETL
  LocalSync --> IngestionETL --> WarehouseDB
  ETL --> WarehouseDB
  FastAPI --> WarehouseDB
  NextJS -->|SWR HTTP| FastAPI
  Streamlit --> ReportsDB
  Streamlit --> WarehouseDB
```

## Monorepo layout

| Project | Responsibility |
|---------|----------------|
| **Finance-Data-Platform** | Mailback pipeline, warehouse ingestion, Streamlit ops UIs |
| **Backend-API** | FastAPI REST layer + ETL from extracted reports |
| **Broker-Frontend** | Next.js dashboard consuming the API |

Projects communicate only through the shared `data/` directory (or `sample-data/` in this public repo). Path resolution uses `FINDASH_DATA_ROOT` in each project's env file.

## Mailback pipeline

**Flow:** Gmail → AWS Lambda → S3 → local sync → ZIP extract → `reports.db`

| Component | Role |
|-----------|------|
| **Lambda** | Gmail search, download registrar ZIPs, upload to S3, write run manifests |
| **Local sync** | Pull new S3 objects, ingest sidecar metadata, trigger extract |
| **Extract** | Decrypt ZIPs, parse filenames, update `messages` + `report_metadata` tables |
| **Streamlit** | Lambda run analytics + local report status |

Deep dive: [mailback_architecture.md](../Finance-Data-Platform/docs/mailback_architecture.md)

## Warehouse ingestion

**Flow:** Extracted CAMS DBF + KFintech CSV → unified `warehouse.db` schema

Stages load scheme master, client master, portfolios, AUM snapshots, transactions, SIP register, and capital gains into registrar-aware tables with `broker_code` for multi-ARN filtering.

Deep dive: [warehouse_ingestion.md](../Finance-Data-Platform/docs/warehouse_ingestion.md)

## API layer

**Stack:** FastAPI on port 8000, SQLite read-only for queries, read-write for ETL.

| Router domain | Endpoints |
|---------------|-----------|
| Overview | KPIs — total AUM, clients, schemes, recent transactions |
| Clients | Search by PAN or client UID |
| Schemes | Scheme-level aggregates |
| Transactions | Paginated transaction history |
| AUM | Snapshots and growth |
| Portfolio | Latest holdings per folio/scheme |
| ETL | Trigger and status |

**Multi-ARN filtering:** Every endpoint accepts `?arn=ARN-xxx` or `arn=ALL`. Registrar filter: `?registrar=CAMS|KFINTECH|ALL`.

**Database access:**
- API reads: `file:warehouse.db?mode=ro`
- ETL writes: read-write connection on same path

Deep dive: [Backend-API architecture](../Backend-API/docs/architecture.md)

## Frontend

**Stack:** Next.js 16, React 19, TypeScript, Tailwind CSS 4, SWR, TanStack Table, Recharts.

| Concern | Implementation |
|---------|----------------|
| API client | Typed fetch wrapper in `lib/api.ts` |
| ARN selection | `ArnContext` + `ArnSelector` — persists selection, appends `?arn=` to API calls |
| Registrar filter | `RegistrarFilter` component |
| Routes | Overview, clients, schemes, transactions, AUM, portfolio |

Deep dive: [Broker-Frontend docs](../Broker-Frontend/docs/frontend.md)

## Cross-cutting concerns

### Path resolution

`FINDASH_DATA_ROOT=../data` points all Python services at the monorepo root data folder. In this public repo, symlink `data` → `sample-data`.

### SQLite WAL mode

Warehouse schema enables WAL journaling for concurrent API reads during ETL writes.

### CORS

Backend allows `http://localhost:3000` by default (`CORS_ORIGINS` in `.env`).

## Security model (public repo)

| Included | Excluded |
|----------|----------|
| Source code, SQL schemas, tests | Gmail OAuth tokens, AWS keys, ZIP passwords |
| Synthetic `sample-data/` | Real broker reports, investor PII |
| `.env.example` templates | Production `config/` secrets |

Production deployment requires private credentials for Gmail API, AWS S3/Lambda, and registrar ZIP passwords. See [aws_mailback_runbook.md](../Finance-Data-Platform/docs/aws_mailback_runbook.md) for operational setup (credentials not shipped here).
