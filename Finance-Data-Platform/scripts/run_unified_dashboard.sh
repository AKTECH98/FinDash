#!/usr/bin/env bash
# Launch the unified Finance Data Platform dashboard.
set -euo pipefail
cd "$(dirname "$0")/.."
exec streamlit run apps/streamlit/unified_dashboard/app.py "$@"
