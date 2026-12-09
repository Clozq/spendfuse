#!/usr/bin/env bash
# Build the Lambda deployment zip: spendfuse package + PyYAML (Linux wheel) + config.
# Usage: scripts/build_lambda.sh [path/to/spendfuse.yml]   -> dist/spendfuse-lambda.zip
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CONFIG="${1:-$ROOT/examples/spendfuse.yml}"
BUILD="$ROOT/build/lambda"
OUT="$ROOT/dist/spendfuse-lambda.zip"

rm -rf "$BUILD" && mkdir -p "$BUILD" "$ROOT/dist"
python3 -m pip install --quiet --target "$BUILD" \
  --platform manylinux2014_x86_64 --implementation cp --python-version 3.12 \
  --only-binary=:all: "PyYAML>=6.0"
cp -R "$ROOT/spendfuse" "$BUILD/spendfuse"
find "$BUILD" -name "__pycache__" -type d -prune -exec rm -rf {} +
cp "$CONFIG" "$BUILD/spendfuse.yml"

# Validate the config before shipping it.
python3 -c "import sys; sys.path.insert(0, '$ROOT'); from spendfuse.config import load_config; load_config('$CONFIG')"

rm -f "$OUT"
(cd "$BUILD" && zip -qr "$OUT" .)
echo "built $OUT"
