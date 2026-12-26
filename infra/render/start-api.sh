#!/usr/bin/env bash
# Start command for the API on Render. Brings the database up to date, copies the
# exam settings into it, then starts the API. The worker runs inside the API
# process when EMBEDDED_WORKER=true.
set -euo pipefail

# The environment's own Python, so no `uv run` wrapper stays in memory beside the app.
PYTHON="$(uv run --no-sync python -c 'import sys; print(sys.executable)')"

"$PYTHON" -m alembic upgrade head
"$PYTHON" -m prepmitra_core.devtools.seed
exec "$PYTHON" -m uvicorn prepmitra_api.main:app --factory --host 0.0.0.0 --port "${PORT:-10000}"
