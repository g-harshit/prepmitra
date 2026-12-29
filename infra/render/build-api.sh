#!/usr/bin/env bash
# Build command for the API on Render.
set -euo pipefail

uv sync --frozen --no-dev

# Compile the Python files now, once. A service waking from sleep is a fresh copy
# of this build, and without this every start compiles them again, which tripled
# the time the first visitor waits. "unchecked-hash" makes Python trust the compiled
# files without comparing dates, which a copied build does not keep reliably.
PREFIX="$(uv run --no-sync python -c 'import sys; print(sys.prefix)')"
"$PREFIX/bin/python" -m compileall -q -j 0 --invalidation-mode unchecked-hash \
  "$PREFIX/lib" apps/api/src apps/worker/src packages/core/src packages/ai/src \
  || echo "Some files could not be compiled. They will be compiled when first used."
