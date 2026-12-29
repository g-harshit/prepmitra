#!/usr/bin/env bash
# Start command for the API on Render.
#
# Render's free plan puts the service to sleep, and the first visitor afterwards
# waits for everything in this file. So it does as little as it can before the API
# answers: the API brings the database up to date itself as it starts
# (PREPARE_DATABASE_ON_START), and the worker waits until the API is listening.
#
# With WORKER_IN_API_SERVICE=true the background worker is started here too, as
# its own process, because Render has no free background workers. It must be a
# separate process and not a thread inside the API: reading a long PDF keeps
# Python busy, the API then answers Render's health check too late, and Render
# restarts the whole service in the middle of the job.
set -euo pipefail

PORT="${PORT:-10000}"

# The environment's own Python, so no `uv run` wrapper stays in memory beside the app.
PYTHON="$PWD/.venv/bin/python"
if [ ! -x "$PYTHON" ]; then
  PYTHON="$(uv run --no-sync python -c 'import sys; print(sys.executable)')"
fi

export PREPARE_DATABASE_ON_START=true

if [ "${WORKER_IN_API_SERVICE:-false}" = "true" ]; then
  (
    # Wait for the API: it updates the database first, and starting both at once
    # on a small machine makes the visitor wait for both.
    until (exec 3<>"/dev/tcp/127.0.0.1/$PORT") 2>/dev/null; do
      sleep 1
    done
    # Lower priority than the API, and started again if it ever stops.
    while true; do
      nice -n 10 "$PYTHON" -m prepmitra_worker.main || true
      echo "The worker stopped. Starting it again in 5 seconds."
      sleep 5
    done
  ) &
fi

exec "$PYTHON" -m uvicorn prepmitra_api.main:app --factory --host 0.0.0.0 --port "$PORT"
