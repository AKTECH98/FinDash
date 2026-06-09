#!/usr/bin/env bash
# Build mailback-lambda-fat.zip for AWS Lambda (Linux x86_64 wheels, no Docker).
#
# Bundles code from services/AWS-Lambda-Service/ and services/mailback/.
# Omits ZIP extractor and local-only stages (extract runs on your machine after S3 sync).
# Output: dist/mailback-lambda-fat.zip at repo root — upload to Lambda, no layers.

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LAMBDA_DIR="$ROOT/services/AWS-Lambda-Service"
OUT="${1:-$ROOT/dist/mailback-lambda-fat.zip}"
PY="${LAMBDA_PYTHON:-3.11}"
PLATFORM="${LAMBDA_PLATFORM:-manylinux2014_x86_64}"

if [[ ! -f "$LAMBDA_DIR/lambda_function.py" ]]; then
  echo "ERROR: Missing $LAMBDA_DIR/lambda_function.py" >&2
  exit 1
fi

BUILD_DIR="$(mktemp -d)"
trap 'rm -rf "$BUILD_DIR"' EXIT
mkdir -p "$(dirname "$OUT")"

echo "Installing Linux (${PLATFORM}) wheels for Python ${PY} ..."
python3 -m pip install --upgrade pip -q
python3 -m pip install \
  -r "$LAMBDA_DIR/requirements.txt" \
  -t "$BUILD_DIR" \
  --platform "$PLATFORM" \
  --python-version "$PY" \
  --implementation cp \
  --only-binary=:all: \
  --upgrade

for pkg in google-api-python-client google-auth-oauthlib google-auth google-auth-httplib2 \
  httplib2 uritemplate pyasn1 rsa cachetools pyparsing; do
  python3 -m pip install "$pkg" -t "$BUILD_DIR" \
    --platform "$PLATFORM" --python-version "$PY" --implementation cp \
    --only-binary=:all: -q 2>/dev/null || \
  python3 -m pip install "$pkg" -t "$BUILD_DIR" -q 2>/dev/null || true
done

cp "$LAMBDA_DIR/lambda_function.py" "$BUILD_DIR/"
mkdir -p "$BUILD_DIR/services"
cp "$ROOT/services/__init__.py" "$BUILD_DIR/services/"
cp -r "$ROOT/services/mailback" "$BUILD_DIR/services/"
rm -rf "$BUILD_DIR/services/mailback/extractor"
rm -f "$BUILD_DIR/services/mailback/pipeline/stages/extract_stage.py"
rm -f "$BUILD_DIR/services/mailback/pipeline/stages/local_stages.py"
rm -f "$BUILD_DIR/services/mailback/pipeline/stages/sync_from_s3_stage.py"
rm -f "$BUILD_DIR/services/mailback/storage/report_database.py"
rm -f "$BUILD_DIR/services/mailback/storage/sidecar_ingest.py"
cp -r "$ROOT/shared" "$ROOT/databases" "$BUILD_DIR/"
find "$BUILD_DIR" -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
find "$BUILD_DIR" -type d -name "*.dist-info" -prune -o -type d -name tests -exec rm -rf {} + 2>/dev/null || true

if ! find "$BUILD_DIR" -name '_cffi_backend*.so' | grep -q .; then
  echo "ERROR: _cffi_backend not found in package. Re-run with LAMBDA_PYTHON=3.11." >&2
  exit 1
fi

(cd "$BUILD_DIR" && zip -rq "$OUT" . -x "*.pyc" -x "*__pycache__*")
echo "Created ${OUT} ($(du -h "$OUT" | cut -f1))"
echo ""
echo "Lambda console:"
echo "  1. Upload ${OUT} as function code"
echo "  2. Layers → remove ALL layers"
echo "  3. Handler: lambda_function.lambda_handler  Runtime: Python ${PY}  Arch: x86_64"
echo "  4. Test"
