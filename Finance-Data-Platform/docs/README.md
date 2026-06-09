# Documentation index

> **Showcase docs:** Start at [../../docs/README.md](../../docs/README.md) for the full index and [../../docs/system-design.md](../../docs/system-design.md) for system design.

Start here for operator and developer docs. See [IMPROVEMENTS.md](IMPROVEMENTS.md) for legacy → current changes.

## Mailback (download + extract)

| Doc | Audience |
|-----|----------|
| [mailback_architecture.md](mailback_architecture.md) | System design, S3, Lambda, `reports.db`, dashboard tabs |
| [aws_lambda_setup_guide.md](aws_lambda_setup_guide.md) | Lambda packaging and deploy |
| [aws_mailback_runbook.md](aws_mailback_runbook.md) | Day-2 ops, sync, S3 keys |
| [apps/streamlit/mailback_dashboard/README.md](../apps/streamlit/mailback_dashboard/README.md) | Streamlit UI tabs and layout |
| [kfintech_reports_analysis.md](kfintech_reports_analysis.md) | KFintech field keys and formats |

## Reference

| Doc | Topic |
|-----|-------|
| [reference/cams_field_guide.md](reference/cams_field_guide.md) | CAMS WBR field semantics |
| [archive/aws_migration_blueprint.md](archive/aws_migration_blueprint.md) | Historical AWS migration plan |

## Scripts

[scripts/README.md](../scripts/README.md) — tiered catalog (daily / deploy / ops / debug).

## Apps (Streamlit)

- Mailback: `streamlit run apps/streamlit/mailback_dashboard/app.py`
- Warehouse ingestion: `streamlit run apps/streamlit/warehouse_ingestion_dashboard/app.py`

## Warehouse ingestion

| Doc | Audience |
|-----|----------|
| [warehouse_ingestion.md](warehouse_ingestion.md) | Pipeline stages, schema, column mappings, CLI |
| [ingestion_dashboard.md](ingestion_dashboard.md) | Streamlit dashboard tabs, Run modal, run history |
| [apps/streamlit/warehouse_ingestion_dashboard/README.md](../apps/streamlit/warehouse_ingestion_dashboard/README.md) | Quick start |
