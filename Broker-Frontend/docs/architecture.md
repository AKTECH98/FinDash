# Architecture

High-level overview. The **frontend** (`Broker-Frontend/`) and **backend** (`Backend-API/`) communicate over HTTP REST within the FinDash monorepo.

```mermaid
flowchart LR
  subgraph ui [this repo]
    Next[Next.js App]
    APIClient[lib/api.ts]
    Next --> APIClient
  end

  subgraph api [backend repo]
    FastAPI[FastAPI :8000]
    ETL[run_etl.py]
    FastAPI --> WH[(warehouse.db)]
    ETL --> WH
  end

  APIClient -->|HTTP JSON| FastAPI
```

See [frontend.md](frontend.md) and backend repo `docs/architecture.md`.
