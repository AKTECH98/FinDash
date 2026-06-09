# Architecture

Documentation for the FinDash **backend** repo: `backend/` + warehouse SQLite.

## Module map

```
├── backend/
│   ├── api/                  # FastAPI (port 8000)
│   │   ├── main.py           # App entry, CORS, routers
│   │   ├── db.py             # get_db (ro), get_rw_db (rw)
│   │   ├── filters.py        # arn_filter, registrar_filter
│   │   └── routers/          # One module per domain
│   └── etl/
│       ├── run_etl.py        # Orchestrator
│       ├── warehouse_db.py   # Schema + upserts
│       └── parsers/          # cams_parser, kfintech_parser
├── database/
│   └── warehouse_schema.sql
└── (runtime data)            # configured via WAREHOUSE_DB_PATH / REPORTS_DB_PATH
```

The **Next.js frontend** (`Broker-Frontend/`) is in the same monorepo. It connects via HTTP on port 3000 with `?arn=` query params.

## System overview

```mermaid
flowchart TB
  subgraph ui [frontend repo]
    Next[Next.js App]
    ArnCtx[ArnContext]
    Next --> ArnCtx
  end

  subgraph api [backend/api]
    FastAPI[FastAPI]
    Routers[routers]
    FastAPI --> Routers
  end

  subgraph etl [backend/etl]
    RunETL[run_etl.py]
    Parsers[cams + kfintech parsers]
    RunETL --> Parsers
  end

  subgraph storage [data]
  WH[(warehouse.db)]
  Extract[mailback_aws/downloads/extracted]
  end

  ArnCtx -->|HTTP arn= query| FastAPI
  Routers -->|read-only SQL| WH
  Next -->|SWR fetch| FastAPI
  RunETL --> Extract
  RunETL --> WH
```

## Database access patterns

| Consumer | Connection | File |
|----------|------------|------|
| API read endpoints | Read-only URI `file:warehouse.db?mode=ro` | `get_db()` |
| ETL + `/api/etl/status` | Read-write | `get_rw_db()` |

Both ETL and API use the same `WAREHOUSE_DB_PATH` (default `data/warehouse.db`).

## Related documentation

- [database.md](database.md) — tables and keys
- [data-ingestion.md](data-ingestion.md) — ETL and parsers
- [development.md](development.md) — run and troubleshoot
