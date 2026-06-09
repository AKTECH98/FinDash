# FinDash Documentation

Central documentation hub for the FinDash public monorepo. Start here, then follow links into per-project deep dives.

## System design

| Document | Description |
|----------|-------------|
| [system-design.md](system-design.md) | Unified end-to-end architecture |
| [data-flow.md](data-flow.md) | Data lifecycle from Gmail ZIP to dashboard |
| [tech-stack.md](tech-stack.md) | Technologies and design decisions |
| [sample-data.md](sample-data.md) | Synthetic demo databases |
| [getting-started.md](getting-started.md) | Installation and local demo |

## Data pipelines (Finance-Data-Platform)

| Document | Description |
|----------|-------------|
| [mailback_architecture.md](../Finance-Data-Platform/docs/mailback_architecture.md) | Lambda → S3 → local extract → `reports.db` |
| [warehouse_ingestion.md](../Finance-Data-Platform/docs/warehouse_ingestion.md) | Warehouse ingestion stages and schema |
| [aws_mailback_runbook.md](../Finance-Data-Platform/docs/aws_mailback_runbook.md) | Day-2 operations and S3 sync |
| [AWS_Integration.md](../Finance-Data-Platform/docs/AWS_Integration.md) | AWS integration overview |
| [ingestion_dashboard.md](../Finance-Data-Platform/docs/ingestion_dashboard.md) | Streamlit ingestion dashboard |
| [kfintech_reports_analysis.md](../Finance-Data-Platform/docs/kfintech_reports_analysis.md) | KFintech field formats |
| [AWS Lambda Service README](../Finance-Data-Platform/services/AWS-Lambda-Service/README.md) | Lambda packaging and handler |
| [Mailback service README](../Finance-Data-Platform/services/mailback/README.md) | Local mailback pipeline |

### Column mapping reference

| Document | Topic |
|----------|-------|
| [Column_Mapping-WBR39_Scheme_Master.md](../Finance-Data-Platform/docs/Column_Mapping-WBR39_Scheme_Master.md) | WBR39 scheme master |
| [Column_Mapping-Transactions.md](../Finance-Data-Platform/docs/Column_Mapping-Transactions.md) | Transaction reports |
| [Column_Mapping-Investor_Master_Reports.md](../Finance-Data-Platform/docs/Column_Mapping-Investor_Master_Reports.md) | Investor master |
| [Column_Mapping-AUM_Reports.md](../Finance-Data-Platform/docs/Column_Mapping-AUM_Reports.md) | AUM reports |

## API and database (Backend-API)

| Document | Description |
|----------|-------------|
| [architecture.md](../Backend-API/docs/architecture.md) | FastAPI module map and ETL |
| [api-reference.md](../Backend-API/docs/api-reference.md) | REST endpoints |
| [database.md](../Backend-API/docs/database.md) | Warehouse tables and indexes |
| [data-ingestion.md](../Backend-API/docs/data-ingestion.md) | ETL inputs and parsers |
| [multi-arn.md](../Backend-API/docs/multi-arn.md) | Multi-ARN filtering |
| [development.md](../Backend-API/docs/development.md) | API setup and troubleshooting |

## Frontend (Broker-Frontend)

| Document | Description |
|----------|-------------|
| [frontend.md](../Broker-Frontend/docs/frontend.md) | Routes and components |
| [architecture.md](../Broker-Frontend/docs/architecture.md) | Next.js ↔ API contract |
| [api-reference.md](../Broker-Frontend/docs/api-reference.md) | Backend contract from UI side |
| [multi-arn.md](../Broker-Frontend/docs/multi-arn.md) | ARN selector and context |
| [development.md](../Broker-Frontend/docs/development.md) | Frontend setup |

## Reference

| Document | Description |
|----------|-------------|
| [cams_field_guide.md](../Finance-Data-Platform/docs/reference/cams_field_guide.md) | CAMS WBR field semantics |

## Development and archive

| Document | Description |
|----------|-------------|
| [github-publish.md](github-publish.md) | Push to GitHub and make original repos private |
| [Finance-Data-Platform scripts](../Finance-Data-Platform/scripts/README.md) | CLI and shell entrypoints |
| [IMPROVEMENTS.md](../Finance-Data-Platform/docs/IMPROVEMENTS.md) | Legacy → current changes |
| [aws_migration_blueprint.md](../Finance-Data-Platform/docs/archive/aws_migration_blueprint.md) | Historical AWS migration plan |
| [branches.md](../Backend-API/docs/branches.md) | Branch history |

> **Note:** Some older docs reference `aws_lambda_setup_guide.md`, which was never committed. Use [aws_mailback_runbook.md](../Finance-Data-Platform/docs/aws_mailback_runbook.md) and the [Lambda service README](../Finance-Data-Platform/services/AWS-Lambda-Service/README.md) instead.
