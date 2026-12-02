#!/usr/bin/env bash
# Domino Data Lab App Launcher for OncoLab Studio v1.0.0 (Research Use Only)
# Preserves zero external telemetry and AI-disabled-by-default invariants.
set -euo pipefail

export ONCOLAB_DATA_DIR="${DOMINO_WORKING_DIR:-/mnt}/.oncolab_data"
export ONCOLAB_HOST="0.0.0.0"
export ONCOLAB_PORT="8888"

mkdir -p "$ONCOLAB_DATA_DIR"

if [ ! -d "frontend/dist" ]; then
  npm --prefix frontend ci && npm --prefix frontend run build
fi

exec python3 -m uvicorn backend.api.app:app --host 0.0.0.0 --port 8888
