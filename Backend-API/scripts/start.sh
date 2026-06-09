#!/bin/bash
# scripts/start.sh — Start FastAPI backend
# Usage: ./scripts/start.sh

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "Starting FinDash API"
echo "===================="
echo "Project: $PROJECT_ROOT"

if [ -f "$PROJECT_ROOT/.venv/bin/activate" ]; then
  source "$PROJECT_ROOT/.venv/bin/activate"
else
  echo "Python venv not found. Create it first:"
  echo "   python3 -m venv .venv && source .venv/bin/activate"
  echo "   pip install -r requirements.txt"
  exit 1
fi

if lsof -ti :8000 >/dev/null 2>&1; then
  echo "Port 8000 is already in use — stop the other process or: lsof -ti :8000 | xargs kill"
fi

cleanup() {
  echo ""
  echo "Stopping API..."
  kill "$FASTAPI_PID" 2>/dev/null
  wait "$FASTAPI_PID" 2>/dev/null
  echo "Stopped."
}
trap cleanup EXIT INT TERM

echo "Note: .env at repo root is loaded automatically by the API (FINDASH_DATA_ROOT, etc.)"
echo "Starting FastAPI on :8000"
cd "$PROJECT_ROOT"
PYTHONPATH="$PROJECT_ROOT" .venv/bin/uvicorn backend.api.main:app \
  --host 127.0.0.1 --port 8000 --reload &
FASTAPI_PID=$!

echo "Waiting for backend..."
BACKEND_OK=0
for i in {1..15}; do
  if curl -sf http://127.0.0.1:8000/api/health >/dev/null 2>&1; then
    echo "Backend ready"
    BACKEND_OK=1
    break
  fi
  sleep 1
done
if [ "$BACKEND_OK" -ne 1 ]; then
  echo "Backend failed to start on http://127.0.0.1:8000"
  exit 1
fi

echo ""
echo "===================="
echo "API running!"
echo "   API:      http://localhost:8000"
echo "   API docs: http://localhost:8000/api/docs"
echo "===================="
echo "Press Ctrl+C to stop"
echo ""

wait
