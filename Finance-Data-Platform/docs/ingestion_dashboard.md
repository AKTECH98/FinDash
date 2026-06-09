# Ingestion Dashboard

Streamlit UI for running warehouse ingestion, filtering report files, and reviewing run history.

Related: [warehouse_ingestion.md](warehouse_ingestion.md) — pipeline stages, schema, column mappings, CLI.

## Launch

```bash
streamlit run apps/streamlit/warehouse_ingestion_dashboard/app.py
```

Or use the helper script:

```bash
./scripts/run_warehouse_ingestion_dashboard.sh
```

Requires `streamlit` and `plotly` (see root `requirements.txt`).

## Architecture

Ingestion runs in a **background thread**. The UI polls `warehouse.db` on a read-only connection for live progress — no subprocess.

```mermaid
flowchart LR
    RunPage[Run Ingestion tab] --> Modal[Run Ingestion modal]
    Modal -->|Confirm Run| Orchestrator[run_ingestion]
    Modal -->|poll| Warehouse[warehouse.db]
    Orchestrator --> Warehouse
    Modal -->|on complete| CommandCenter[Command Center tab]
```

Tables used for monitoring:

| Table | Purpose |
|-------|---------|
| `ingestion_runs` | Run status, timing, summary JSON |
| `ingestion_run_events` | Live log events (INFO/WARN/ERROR) |
| `ingestion_run_files` | Per-file row counts |
| `ingested_source_files` | Dedup ledger |
| `broker_sync_state` | Broker watermarks |

File logs: `data/ingestion/logs/run_{run_id}.log`

## Navigation

The app uses a **single-page shell** with a global header and four top tabs (sidebar collapsed), matching the Mailback dashboard tab style:

| Tab | Purpose |
|-----|---------|
| **Command Center** | Read-only overview of the latest run and inspection hints |
| **Run Ingestion** | Configure scope and launch runs |
| **Run History** | Filter runs and drill into files, charts, and event log |
| **Broker Coverage** | Per-broker transaction and AUM gap analysis |

After a run completes, the app switches to the **Command Center** tab automatically.

## Tabs

### Command Center

- KPI rows for latest run status, last success/failure, file and row counts, WARN/ERROR/conflict counts
- **Latest Run** panel with kind badge and timing
- **What to inspect next** hints (failures, warnings, conflicts, or all-clear)

When a run is in progress, hints note that live progress appears in the Run Ingestion modal on **Run Ingestion**.

### Run Ingestion

Header row: **Run Ingestion** title (left) and **Run** button (right). The button is disabled while a run is active.

Two-column control panel below:

- **Left — Configuration**
  - Configured warehouse, reports, and KFintech scheme master paths (read-only caption)
  - **Run mode** — *Full (auto)*, *Single stage*, or *Multiple stages*
  - **Strict FK** — fail run on foreign-key violations (default: skip bad rows)
- **Right — Report files**
  - Filter by broker (multiselect) and report type (multiselect)
  - Selectable table with checkbox column: ingested status, report type, broker, dates, filename
  - Run scoping (checked rows take priority; if none checked, filter fallback applies):
    - **Rows checked** — custom ingestion for selected files only (`message_ids`)
    - **No rows checked, no filters** — staged auto pipeline for all brokers
    - **No rows checked, broker filter only** — staged auto for selected ARNs
    - **No rows checked, report type filter** — custom ingestion for all files matching filters
  - Already-ingested selected files show a warning and are skipped at load time

**Overlap skip logs** (WARN in Events / log file) apply to all **staged** runs (Full auto, stages 2/3), not custom selection. See [warehouse_ingestion.md](warehouse_ingestion.md#overlap-skip-logging-staged-runs).

When you click **Run**, a single **Run Ingestion** modal opens in two phases (only after an explicit Run click — not on tab navigation or unrelated reruns):

1. **Run Config** — resolved scope KPIs with **Cancel** and **Confirm Run**.
2. **Ingestion in progress** — after confirm, the same modal shows live progress (bar, KPIs, latest event) and polls the DB every ~1s while status is `running`.
3. On completion, the modal closes, a toast appears, and the app switches to **Command Center**.
4. The Run page returns to the config form (no inline post-run detail).

If a run is already active (this session or another Streamlit trigger), **Run** stays disabled until it finishes.

### Run History

- Pre-populated **Run** dropdown (latest first): `{started_at} · {run kind} · {status} · {run_id}`
- Filters: status, date range, has issues, search
- Selected run drilldown: header, summary KPIs, files table, charts, event log
- **No Issue Summary section** — warnings and overlap detail remain in the event log
- Raw log file in collapsed expander at bottom

### Broker Coverage

- **Broker** selectbox — one broker at a time (brokers with transaction or AUM files in catalog or ingested ledger)
- Tabs: **Transactions** (WBR2, MFSD201, MFSD307) and **AUM** (WBR22, MFSD203, MFSD310)
- Investor/client reports are excluded
- Coverage window: **1990-01-01** through today
- KPI row: coverage %, gap count, total gap days, un-ingested catalog file count
- Timeline chart: blue = ingested, orange = catalog-only (available but not ingested), red dashed = gaps
- Gap table with `from_date`, `to_date`, `days`, and status:
  - *File available, not ingested* — mailback has a file overlapping the gap
  - *No file in catalog* — no known file for that period
- **Un-ingested files** table: report type, date range, filename, mail received, message ID, local path

## Default paths

| Setting | Default |
|---------|---------|
| Warehouse DB | `data/ingestion/warehouse.db` |
| Reports DB | `data/mailback_aws/reports.db` |
| Downloads root | `data/mailback_aws/downloads` |
| KFintech scheme master | `data/KFinTech_Scheme_Master.csv` |

Paths are fixed in code (`services/ingestion/config.py`).

## Package layout

```text
apps/streamlit/
  shared/
    db.py           # readonly SQLite helpers
    styles.py       # header CSS, KPI cards
    components.py   # Plotly defaults, section headers
  warehouse_ingestion_dashboard/
    app.py                  # entry point + tab navigation
    styles.py               # warehouse layout CSS
    run_modal.py              # unified Run Ingestion modal (Run Config + progress)
    runner.py               # background thread + poll
    queries.py              # SQL for runs, events, coverage
    report_filters.py       # broker/report filters + selectable file table
    run_scope.py            # pure scope resolution for Run page
    coverage.py             # gap merge/subtract helpers
    components.py           # progress bar, run charts
    views/
      command_center.py
      run.py
      run_log.py
      broker_coverage.py
```

## CLI equivalent

The dashboard calls the same `run_ingestion(OrchestratorConfig(...))` API as the CLI:

```bash
python scripts/run_ingestion.py --stage 1
python scripts/run_ingestion.py --broker ARN-358624 --stage 2
python scripts/run_ingestion.py --message-id abc123 --message-id def456
```

UI runs set `trigger_mode="streamlit"` for audit filtering in `ingestion_runs`.

## Limitations

- One active run per browser session (concurrency guard)
- Already-ingested files cannot be force-re-ingested from the UI
- No cancel button (run completes in background thread)
- Progress polling reruns inside the Run Ingestion modal every ~1s while status is `running`
- No cancel during the progress phase — wait for the run to finish or close the browser tab

## Future work

- **Broker-wise data update date ranges (TODO)** — In Run History / run logs, show per broker what date range of data was updated in that ingestion run (e.g. `ARN-358624 · transactions 2024-01-01 → 2024-03-31`). Source data likely available from `ingestion_run_files.from_date` / `to_date` aggregated by broker, plus `broker_sync_state` watermark changes logged at run completion. See also [warehouse_ingestion.md](warehouse_ingestion.md#todo--dashboard-and-observability).
