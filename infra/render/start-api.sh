#!/usr/bin/env bash
# Start command for the API on Render. Brings the database up to date, copies the
# exam settings into it, then starts the API.
#
# With WORKER_IN_API_SERVICE=true the background worker is started here too, as
# its own process, because Render has no free background workers. It must be a
# separate process and not a thread inside the API: reading a long PDF keeps
# Python busy, the API then answers Render's health check too late, and Render
# restarts the whole service in the middle of the job.
set -euo pipefail

# The environment's own Python, so no `uv run` wrapper stays in memory beside the app.
PYTHON="$(uv run --no-sync python -c 'import sys; print(sys.executable)')"

"$PYTHON" -m alembic upgrade head
"$PYTHON" -m prepmitra_core.devtools.seed

if [ "${WORKER_IN_API_SERVICE:-false}" = "true" ]; then
  (
    # Lower priority than the API, and started again if it ever stops.
    while true; do
      nice -n 10 "$PYTHON" -m prepmitra_worker.main || true
      echo "The worker stopped. Starting it again in 5 seconds."
      sleep 5
    done
  ) &
fi

exec "$PYTHON" -m uvicorn prepmitra_api.main:app --factory --host 0.0.0.0 --port "${PORT:-10000}"
