#!/usr/bin/env bash
#
# Start Annam: the API on 8000 and the web app on 5173.
#
#   ./run.sh
#
# Safe to run twice in a row. It frees both ports first, because
# `uvicorn --reload` runs a worker that can outlive its parent and leave
# port 8000 held, which would make the next start fail.
set -euo pipefail
cd "$(dirname "$0")"

BACKEND="$PWD/backend"
FRONTEND="$PWD/frontend"
PYTHON="$BACKEND/.venv/bin/python"

free_port() {
  local port="$1" pids
  pids="$(lsof -ti tcp:"$port" 2>/dev/null || true)"
  [ -z "$pids" ] && return 0
  echo "  port $port was still in use, freeing it"
  kill $pids 2>/dev/null || true
  sleep 1
  pids="$(lsof -ti tcp:"$port" 2>/dev/null || true)"
  [ -n "$pids" ] && kill -9 $pids 2>/dev/null || true
  return 0
}

API_PID=""
WEB_PID=""
CLEANED=0

cleanup() {
  # Disarm first. The trap must never be able to re-enter itself, or
  # stopping the script turns into an endless loop.
  [ "$CLEANED" = "1" ] && return 0
  CLEANED=1
  trap - EXIT INT TERM
  echo
  echo "Stopping Annam."
  [ -n "$API_PID" ] && kill "$API_PID" 2>/dev/null || true
  [ -n "$WEB_PID" ] && kill "$WEB_PID" 2>/dev/null || true
  sleep 1
  free_port 8000
  free_port 5173
  return 0
}
trap cleanup EXIT INT TERM

# ---------------------------------------------------------------- setup

py_ok() { "$1" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; }

find_python() {
  for candidate in python3.13 python3.12 python3.11 /opt/homebrew/bin/python3 /usr/local/bin/python3 python3; do
    if command -v "$candidate" >/dev/null 2>&1 && py_ok "$candidate"; then
      command -v "$candidate"
      return 0
    fi
  done
  return 1
}

if [ -x "$PYTHON" ] && ! py_ok "$PYTHON"; then
  echo "The existing Python environment is older than 3.11, rebuilding it ..."
  mv "$BACKEND/.venv" "$BACKEND/.venv-old-$(date +%s)"
fi

if [ ! -x "$PYTHON" ]; then
  if ! BASE_PYTHON="$(find_python)"; then
    echo "Annam needs Python 3.11 or newer. Install it with:  brew install python@3.12"
    exit 1
  fi
  echo "Creating the Python environment with $BASE_PYTHON, this takes a minute the first time ..."
  "$BASE_PYTHON" -m venv "$BACKEND/.venv"
  "$PYTHON" -m pip install --quiet --upgrade pip
fi

STAMP="$BACKEND/.venv/.requirements"
WANT="$(cat "$BACKEND/requirements.txt" "$BACKEND/requirements-dev.txt" | shasum | cut -d' ' -f1)"
if [ "$(cat "$STAMP" 2>/dev/null)" != "$WANT" ]; then
  echo "Installing the Python packages ..."
  "$PYTHON" -m pip install --quiet -r "$BACKEND/requirements-dev.txt"
  echo "$WANT" > "$STAMP"
fi

NODE_STAMP="$FRONTEND/node_modules/.annam-lock"
NODE_WANT="$(shasum "$FRONTEND/package-lock.json" | cut -d' ' -f1)"
if [ "$(cat "$NODE_STAMP" 2>/dev/null)" != "$NODE_WANT" ]; then
  echo "Installing the front end packages ..."
  (cd "$FRONTEND" && npm install --silent)
  echo "$NODE_WANT" > "$NODE_STAMP"
fi

if [ ! -f "$BACKEND/annam.db" ]; then
  echo "Seeding the demo data ..."
  (cd "$BACKEND" && "$PYTHON" -m scripts.seed)
fi

echo "Checking the ports ..."
free_port 8000
free_port 5173

# ---------------------------------------------------------------- start

(cd "$BACKEND" && exec "$PYTHON" -m uvicorn app.main:app --reload --port 8000) &
API_PID=$!

(cd "$FRONTEND" && exec npm run dev) &
WEB_PID=$!

cat <<'BANNER'

  Annam is starting.

    Web app   http://localhost:5173
    API docs  http://localhost:8000/docs

    Business  akash@sharmabakery.in            Annam@2026
    NGO       coordinator@hopefoundation.org   Annam@2026

  Press Ctrl+C to stop both.

BANNER

wait
