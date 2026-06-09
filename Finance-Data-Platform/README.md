# Finance Dashboard

A **monorepo** for personal finance data pipelines, dashboards, and storage. Each domain (CAMS mailback today; portfolio, brokers, etc. later) lives in its own **service**, **database schema**, and **runtime data** folder, with UIs under `apps/`.

Part of the **[FinDash public monorepo](../README.md)**. Documentation hub: [`../docs/README.md`](../docs/README.md).

---

## What this repo is

| Layer | Role | Location |
|-------|------|----------|
| **Services** | Backend logic: fetch, transform, persist | [`services/`](services/) |
| **Databases** | Versioned SQL schemas (source of truth) | [`databases/`](databases/) |
| **Data** | Runtime SQLite, downloads (gitignored) | [`data/`](data/) |
| **Apps** | Streamlit dashboards | [`apps/streamlit/`](apps/streamlit/) |
| **Config** | Shared secrets and OAuth tokens | [`config/`](config/) |
| **Shared** | Cross-service paths and small helpers | [`shared/`](shared/) |

**Currently implemented:** [Mailback service](services/mailback/) — **AWS Lambda** downloads CAMS/KFintech `.zip` files to S3; **local** syncs from S3, extracts ZIPs, and fills `reports.db`, plus the [Mailback Dashboard](apps/streamlit/mailback_dashboard/) ([UI docs](apps/streamlit/mailback_dashboard/README.md), Lambda run manifests + local reports).

---

## Repository map

```
Financial-Dashboard/
├── README.md                 ← you are here (master doc)
├── requirements.txt
│
├── config/                   # secrets (see config/.env.example)
├── shared/                   # PROJECT_ROOT, data_dir(), schema_path()
├── services/                 # backend domains (no UI)
│   ├── mailback/             # CAMS/KFintech mailback (local sync + extract)
│   └── AWS-Lambda-Service/   # Lambda handler (Gmail → S3)
├── databases/                # schema.sql per service
│   └── mailback/
├── data/                     # runtime per service (gitignored)
│   └── mailback_aws/         # local sync, reports.db, _runs/
├── apps/streamlit/
│   └── mailback_dashboard/   # Mailback Streamlit UI
└── scripts/
    ├── run_mailback.py       # local mailback pipeline (S3 sync + extract)
    ├── sync_downloads.sh     # same as run_mailback
    ├── sync_dashboard.sh     # sync + Streamlit mailback UI
    └── package_lambda_linux.sh
```

---

## Architecture

```mermaid
flowchart TB
    subgraph apps_layer [Apps]
        ST[streamlit/mailback_dashboard]
    end

    subgraph services_layer [Services]
        MB[services/mailback]
    end

    subgraph persistence [Persistence]
        SCHEMA_MB[databases/mailback/schema.sql]
        RUNTIME_MB[data/mailback_aws]
    end

    subgraph secrets [Config]
        ENV[config/.env]
        OAUTH[config/tokens]
    end

    ST -->|Python import| MB
    MB --> SCHEMA_MB
    MB --> RUNTIME_MB
    MB --> ENV
    MB --> OAUTH
```

**Rules**

- Apps import **services**; services never import apps.
- One SQLite DB (and download tree) per service under `data/{name}/`.
- Schemas live only under `databases/{name}/`, not in `data/`.
- Do not import another service’s `storage/` module; use `shared/paths.py` for cross-cutting paths.

---

## Quick start

### Prerequisites

- Python 3.11+
- Google Cloud project with **Gmail API** enabled (for mailback)
- OAuth 2.0 Desktop client JSON (`client_secret_*.json`)
- CAMS mailback ZIP password(s)

### Install

```bash
# From monorepo root (FinDash-Public/)
python3 scripts/seed_sample_data.py
ln -sf sample-data data
cd Finance-Data-Platform
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp config/.env.example config/.env
```

### Workspace layout (monorepo)

This folder lives inside the FinDash monorepo beside `Backend-API` and `Broker-Frontend`. Runtime data lives in the parent `sample-data/` directory (symlink as `data/`). Set in `config/.env`:

```env
FINDASH_DATA_ROOT=../data
```

Mailback writes to `../data/mailback_aws/`; ingestion uses `../data/ingestion/warehouse.db`. Standalone clones omit this variable and use in-repo `data/` as before.

### Configure

1. Put `client_secret_*.json` in [`config/`](config/).
2. Copy [`config/.env.example`](config/.env.example) to `config/.env` and set:

```env
GMAIL_QUERY="(from:donotreply@camsonline.com subject:mailback) OR (from:distributorcare@kfintech.com)"
ZIP_PASSWORDS=password1,password2
S3_BUCKET_NAME=your-bucket-name
MAX_DOWNLOAD_RETRIES=1
MAILBACK_LOG_LEVEL=INFO
```

See [`config/.env.example`](config/.env.example) for optional `DOWNLOAD_PROXY`, S3 prefixes, and date windows.

3. Gmail OAuth: `config/client_secret*.json` → `config/tokens/gmail.json`. For Lambda, upload token to S3 (`python scripts/refresh_gmail_token.py --oauth --upload`).

### Run

| Task | Command |
|------|---------|
| Mailback local sync + extract | `./scripts/sync_downloads.sh` or `python scripts/run_mailback.py` |
| Mailback dashboard (sync + UI) | `./scripts/sync_dashboard.sh` |
| Mailback Dashboard only | `streamlit run apps/streamlit/mailback_dashboard/app.py` |
| Lambda deploy zip | `./scripts/package_lambda_linux.sh` |

Use the project venv so dependencies match: `source .venv/bin/activate` then the commands above (or call `.venv/bin/python scripts/...` directly).

---

## Services

| Service | Purpose | CLI | Schema | Runtime data |
|---------|---------|-----|--------|----------------|
| **mailback** | Lambda → S3; local sync + extract → `reports.db` (CAMS + KFintech) | `scripts/run_mailback.py`, [`scripts/README.md`](scripts/README.md) | [`databases/mailback/schema.sql`](databases/mailback/schema.sql) | `data/mailback_aws/` |

Pipeline docs: [`docs/mailback_architecture.md`](docs/mailback_architecture.md) · [`services/mailback/README.md`](services/mailback/README.md) · AWS: [`docs/aws_mailback_runbook.md`](docs/aws_mailback_runbook.md), [`docs/aws_lambda_setup_guide.md`](docs/aws_lambda_setup_guide.md) · Mailback UI: [`apps/streamlit/mailback_dashboard/README.md`](apps/streamlit/mailback_dashboard/README.md)

### Documentation

See [`docs/README.md`](docs/README.md) for the full index. Key docs:

| Doc | Topic |
|-----|-------|
| [`docs/mailback_architecture.md`](docs/mailback_architecture.md) | Mailback pipeline, S3, Lambda, reports.db |
| [`docs/kfintech_reports_analysis.md`](docs/kfintech_reports_analysis.md) | KFintech report formats and keys |
| [`docs/reference/cams_field_guide.md`](docs/reference/cams_field_guide.md) | CAMS WBR field definitions |
| [`docs/IMPROVEMENTS.md`](docs/IMPROVEMENTS.md) | Legacy → current improvements |

### Adding a new service

1. `services/{name}/` — config, domain logic, optional `cli.py`
2. `databases/{name}/schema.sql`
3. `data/{name}/` — created at runtime (gitignored)
4. `scripts/run_{name}.py` — thin entry script
5. Wire UI in `apps/streamlit/...`

Use [`shared/paths.py`](shared/paths.py):

```python
from shared.paths import data_dir, schema_path

DATA = data_dir("my_service")
DB_PATH = DATA / "reports.db"
SCHEMA = schema_path("my_service")
```

---

## Apps

| App | Stack | Entry | Notes |
|-----|-------|-------|-------|
| Mailback Dashboard | Streamlit | [`apps/streamlit/mailback_dashboard/app.py`](apps/streamlit/mailback_dashboard/app.py) | Lambda run manifests + local `reports.db`, S3 sync — [UI README](apps/streamlit/mailback_dashboard/README.md) |

---

## Configuration

Shared secrets: **`config/.env`** (see [`.env.example`](config/.env.example)).

| Variable | Used by | Description |
|----------|---------|-------------|
| `GMAIL_QUERY` | mailback | Gmail search query (CAMS + KFintech) |
| `S3_BUCKET_NAME` | mailback | S3 bucket for Lambda + local sync |
| `ZIP_PASSWORDS` | mailback | Comma-separated ZIP passwords (local extract only) |
| `GMAIL_CLIENT_SECRET_FILE` | mailback | Optional override path to OAuth JSON |
| `MAX_DOWNLOAD_RETRIES` | mailback | Per-message download attempts before terminal `failed` / skip (default `1` = no automatic retry) |
| `MAILBACK_LOG_LEVEL` | mailback | CLI pipeline log level (default `INFO`) |
| `DOWNLOAD_PROXY` | mailback | Optional HTTP(S) proxy for geo-restricted links |
| `DOWNLOAD_RETRY_BACKOFF_SEC` | mailback | Sleep between retries when `MAX_DOWNLOAD_RETRIES` > 1 (default `0`) |
| `GMAIL_DATE_FROM` / `GMAIL_DATE_TO` | mailback | Optional search window for CLI / dashboard (`YYYY-MM-DD`; default yesterday → today) |
| `GMAIL_MAX_RESULTS` | mailback | Optional cap on messages per run (default: no limit) |

Other defaults (`EXCLUDED_SUBJECTS`, etc.) live in [`services/mailback/config.py`](services/mailback/config.py).

---

## Security

Never commit anything under `config/` except [`config/.env.example`](config/.env.example) (copy it to `config/.env` locally). That includes `.env`, `client_secret_*.json`, and `tokens/gmail.json`.

Also never commit `data/` or `.venv/`. See [`.gitignore`](.gitignore).

---

## Development

```bash
# From repo root
source .venv/bin/activate
python -m compileall .
python scripts/run_mailback.py
streamlit run apps/streamlit/mailback_dashboard/app.py
```

Tests:

```bash
python -m pytest tests/services/mailback/ tests/apps/streamlit/ -q
```

Broader test layout: [`tests/conftest.py`](tests/conftest.py).

---

## Roadmap

- [x] Monorepo layout (`services/`, `apps/`, `databases/`, `data/`)
- [x] Mailback pipeline (Lambda + S3 + local sync) + Streamlit dashboard
- [x] `config/.env.example`
- [ ] Second service (e.g. portfolio / holdings)
- [ ] Scheduled / incremental Gmail runs
- [ ] Headless OAuth for remote Streamlit

---

## License

[MIT](../LICENSE) — see the monorepo root.
