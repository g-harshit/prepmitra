#!/usr/bin/env bash
# Install what PrepMitra needs on this computer, start it, and keep it up to date.
#
#   bash run-local.sh              start, and restart whenever main changes on GitHub
#   bash run-local.sh --no-watch   start once and leave it alone
#
# Stop with Ctrl+C.
set -euo pipefail
cd "$(dirname "$0")"

WATCH=1
[ "${1:-}" = "--no-watch" ] && WATCH=0
CHECK_SECONDS="${PREPMITRA_CHECK_SECONDS:-30}"

say() { printf '\n==> %s\n' "$1"; }
have() { command -v "$1" >/dev/null 2>&1; }
stop() { printf '\nERROR: %s\n' "$1" >&2; exit 1; }

# ---------- tools ----------
if ! have uv; then
  if have brew; then
    say "Installing uv with Homebrew"
    brew install uv
  else
    say "Installing uv with its official installer"
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.local/bin:$PATH"
  fi
fi

if ! have node; then
  have brew || stop "Node.js is not installed. Install version 22 from https://nodejs.org and run this again."
  say "Installing Node.js with Homebrew"
  brew install node
fi
node -e 'const [a, b] = process.versions.node.split(".").map(Number); process.exit(a > 20 || (a === 20 && b >= 9) ? 0 : 1)' \
  || stop "Node.js $(node -v) is too old. Version 20.9 or newer is needed; 22 is recommended."

if ! have pnpm; then
  if have brew; then
    say "Installing pnpm with Homebrew"
    brew install pnpm
  else
    say "Installing pnpm with npm"
    npm install -g pnpm
  fi
fi

# ---------- settings ----------
if [ ! -f .env ]; then
  say "Creating .env with local defaults"
  secret=$(uv run --no-project python -c "import secrets; print(secrets.token_urlsafe(48))")
  cat > .env <<ENV
DATABASE_URL=sqlite:///.data/prepmitra.db
STORAGE_BACKEND=local
SESSION_SECRET=$secret
AUTH_DEV_LOGIN=true
AI_PROVIDER=fake
OPENAI_API_KEY=
OPENAI_MODEL=gpt-6.3-astra
ENV
fi
mkdir -p .data

# ---------- processes ----------
PIDS=()

# Stop a process and everything it started. Works on macOS and Linux.
kill_tree() {
  local child
  for child in $(pgrep -P "$1" 2>/dev/null || true); do
    kill_tree "$child"
  done
  kill "$1" 2>/dev/null || true
}

stop_app() {
  local pid
  for pid in "${PIDS[@]:-}"; do
    [ -n "$pid" ] && kill_tree "$pid"
  done
  for pid in "${PIDS[@]:-}"; do
    [ -n "$pid" ] && wait "$pid" 2>/dev/null || true
  done
  PIDS=()
}

port_busy() { have lsof && lsof -nP -iTCP:"$1" -sTCP:LISTEN >/dev/null 2>&1; }

wait_for_ports() {
  local port tries
  for port in 3000 8000; do
    tries=0
    while port_busy "$port"; do
      tries=$((tries + 1))
      [ "$tries" -gt 20 ] && stop "Port $port is already in use. Close the program using it and run this again."
      sleep 0.5
    done
  done
}

prepare() {
  say "Installing Python packages"
  uv sync
  say "Installing JavaScript packages"
  pnpm install
  say "Updating the database and exam settings"
  uv run alembic upgrade head
  uv run python -m prepmitra_core.devtools.seed
  if [ ! -f .data/samples/sample-paper.pdf ]; then
    say "Writing sample PDFs to .data/samples"
    uv run python -m prepmitra_core.devtools.sample_pdfs .data/samples
  fi
}

start_app() {
  wait_for_ports
  say "Starting the API, the worker and the web app. Open http://localhost:3000  (Ctrl+C stops everything)"
  uv run uvicorn prepmitra_api.main:app --factory --port 8000 &
  PIDS+=($!)
  uv run python -m prepmitra_worker.main &
  PIDS+=($!)
  pnpm --filter @prepmitra/web dev &
  PIDS+=($!)
}

trap 'trap - INT TERM EXIT; stop_app; exit 0' INT TERM
trap 'stop_app' EXIT

# ---------- keep up with main ----------
# Returns 0 when new commits were pulled.
pull_if_main_moved() {
  git rev-parse --git-dir >/dev/null 2>&1 || return 1
  [ "$(git rev-parse --abbrev-ref HEAD)" = "main" ] || return 1
  git fetch --quiet origin main 2>/dev/null || return 1
  local here there
  here=$(git rev-parse HEAD)
  there=$(git rev-parse FETCH_HEAD)
  [ "$here" = "$there" ] && return 1
  # Only move forward, and never over changes made on this computer.
  git merge-base --is-ancestor "$here" "$there" || return 1
  if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
    if [ "${WARNED:-}" != "$there" ]; then
      say "main has new changes, but files here were edited. Commit or undo them to get updates."
      WARNED="$there"
    fi
    return 1
  fi
  say "main changed on GitHub. Updating and restarting."
  stop_app
  if ! git merge --quiet --ff-only "$there"; then
    say "The update could not be applied. Starting the current version again."
    start_app
    return 1
  fi
}

prepare
start_app

if [ "$WATCH" = 1 ]; then
  if [ "$(git rev-parse --abbrev-ref HEAD 2>/dev/null)" = "main" ]; then
    say "Watching GitHub: the app restarts by itself when main changes (checked every ${CHECK_SECONDS}s)"
  else
    say "Not on the main branch, so updates from GitHub are not picked up. Run: git checkout main"
  fi
  while true; do
    sleep "$CHECK_SECONDS"
    if pull_if_main_moved; then
      # Start again from the top, so a newer copy of this script is used.
      trap - EXIT
      exec bash "./$(basename "$0")" "$@"
    fi
  done
else
  wait
fi
