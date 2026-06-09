#!/usr/bin/env bash
# Pull mailback state from S3, extract ZIPs locally, optionally launch Streamlit.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

# Sync DB + downloads from S3, extract ZIPs, delete local ZIP archives.
"$ROOT/scripts/sync_downloads.sh"

if [[ "${1:-}" == "--no-ui" ]]; then
  exit 0
fi

echo "Launching dashboard ..."
if [[ -f .venv/bin/activate ]]; then
  # shellcheck source=/dev/null
  source .venv/bin/activate
fi
exec streamlit run apps/streamlit/mailback_dashboard/app.py
