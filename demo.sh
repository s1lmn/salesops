#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export NEXT_TELEMETRY_DISABLED=1
if [[ ! -x .venv/bin/python ]]; then python3 -m venv .venv; fi
.venv/bin/python -m pip install --disable-pip-version-check -r requirements.txt
npm ci --prefix web --no-audit --no-fund
npm run build --prefix web
exec bash scripts/serve.sh "$@"
