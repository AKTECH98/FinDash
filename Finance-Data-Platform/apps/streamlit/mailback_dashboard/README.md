# Mailback Dashboard (Streamlit UI)

Browse CAMS/KFintech reports and refresh from AWS (header **Refresh** — S3 sync + local extract → `reports.db`). Inspect **Lambda run manifests**, local catalog analytics, and source emails across four tabs.

**Backend:** [`services/mailback/README.md`](../../../services/mailback/README.md) · **Architecture:** [`docs/mailback_architecture.md`](../../../docs/mailback_architecture.md)

This app is a thin presentation layer: pipeline runs via [`services/mailback/use_cases/`](../../../services/mailback/use_cases/); catalog and preview tabs read SQLite through [`services/mailback/queries/dashboard_queries.py`](../../../services/mailback/queries/dashboard_queries.py). Shared chart helpers live in [`services/mailback/analytics/`](../../../services/mailback/analytics/). UI building blocks: [`styles.py`](styles.py), [`components.py`](components.py), tab modules under [`mailback/`](mailback/).

## Run

```bash
./scripts/sync_dashboard.sh
# or (with project venv):
source .venv/bin/activate
streamlit run apps/streamlit/mailback_dashboard/app.py
```

Requires `S3_BUCKET_NAME` and `ZIP_PASSWORDS` in `config/.env` for **Refresh**. Email Inspector live fetch requires `config/tokens/gmail.json` (local OAuth).

## Tabs

| Tab | Purpose |
|-----|---------|
| **Command Center** | Latest Lambda run outcomes, aggregate Lambda pipeline health, local catalog health |
| **Lambda runs** | Full-width S3 dashboard from `_runs/*.json` (Historical Runs, per-run KPIs, funnel, classification) |
| **Local Catalog** | SQLite overview (broker filter, KPI cards incl. Failed, CAMS/KFintech report mix pies, download frequency with period filter) |
| **Email Inspector** | Verification queue (Lambda + local sources), row inspector, live Gmail fetch, **Open in Gmail** |

Global **Broker code** filter in the header applies to Local Catalog, Command Center local metrics, Lambda email counts, and Email Inspector.

## Lambda runs layout (top → bottom)

1. **Historical Runs** — period filter (Daily/Weekly/Monthly/Yearly) + stacked chart across manifests
2. **Select Run Log** dropdown — pick a run manifest (newest first; defaults to newest **successful** run with data)
3. **Report header** — Report date/time, Search window, Start time, Finish time
4. **Registrar** pills (CAMS / KFINTECH) — filters the selected run only
5. **Five KPI cards** — Emails scanned, New, Already in S3, No content, Failures
6. **Email → S3 Processing Funnel**
7. **Email classification** and **Skipped / filtered categories** (side by side)

Email row verification (select row, inspector, Open in Gmail) is on the **Email Inspector** tab.

**Failed local runs:** JSON with `"source": "local"` are written only when **Refresh** fails. They have empty `emails`/`files`; the UI shows a warning when selected.

## Local Catalog layout

1. **Overview** — Total files, CAMS, KFintech, Failed metric cards
2. **Report mix** — CAMS and KFintech pie charts (consistent colors per `report_no`)
3. **Period filter** — Daily/Weekly/Monthly/Yearly (shared with Historical Runs windows)
4. **Download frequency** — stacked bars by mail received date, same color map as pies

## Data flow

```mermaid
flowchart TB
    Lambda[Lambda] --> S3[(S3 delivered_reports)]
    S3 --> Runs[_runs/*.json]
    Runs --> CommandCenter[Command Center]
    Runs --> LambdaTab[Lambda runs tab]
    S3 --> Refresh[Header Refresh]
    Refresh --> DB[(reports.db)]
    DB --> Local[Local Catalog tab]
    DB --> Preview[Email Inspector tab]
    Runs --> Preview
```

## Related

- [`docs/mailback_architecture.md`](../../../docs/mailback_architecture.md) — end-to-end flow, schema, manifests, queries
- [`scripts/README.md`](../../../scripts/README.md)
- [`docs/aws_mailback_runbook.md`](../../../docs/aws_mailback_runbook.md)
