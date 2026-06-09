#!/usr/bin/env bash
# Pull mailback state from S3 and extract ZIPs locally (local pipeline).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

# shellcheck source=scripts/load_mailback_env.sh
source "$ROOT/scripts/load_mailback_env.sh"
_load_mailback_env "$ROOT"

BUCKET_NAME="${S3_BUCKET_NAME:-${MAILBACK_S3_BUCKET:-}}"
if [[ -z "$BUCKET_NAME" ]]; then
  echo "Set S3_BUCKET_NAME in config/.env (see config/.env.example) or export it."
  exit 1
fi

PYTHON="${ROOT}/.venv/bin/python"
if [[ ! -x "$PYTHON" ]]; then
  PYTHON="$(command -v python3)"
fi

echo "Bucket: ${BUCKET_NAME}"
echo "Running local pipeline (S3 sync + ZIP extract) ..."
"$PYTHON" "$ROOT/scripts/run_mailback.py"

echo "Sync and local extract complete."
