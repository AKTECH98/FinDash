#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
if [[ -d .venv ]]; then
  source .venv/bin/activate
fi
exec streamlit run apps/streamlit/warehouse_ingestion_dashboard/app.py "$@"
