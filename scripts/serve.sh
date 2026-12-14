#!/usr/bin/env bash
# Production Next entry point plus FastAPI, isolated on loopback. Optional lab topology for CI.
set -euo pipefail
cd "$(dirname "$0")/.."
export NEXT_TELEMETRY_DISABLED=1
export PATH="$PWD/.venv/bin:$PATH"
mkdir -p .data
pids=()
start() {
    local label="$1"; shift
    "$@" >".data/$label.log" 2>&1 &
    pids+=("$!")
}
cleanup() {
  for pid in "${pids[@]}"; do kill "$pid" 2>/dev/null || true; done
  wait || true
}
trap cleanup EXIT
trap 'exit 130' INT TERM
if [[ "${FULL_LAB:-}" == 1 ]]; then
  : "${REDIS_URL:?Set REDIS_URL for full lab}"
  : "${DATABASE_URL:?Set DATABASE_URL for full lab}"
  export SIMULATOR_NETWORK=loopback
  python -m salesops.db
  start bitrix env CRM_SIM=bitrix python -m uvicorn salesops.simulator:make_simulator --factory --host 127.0.0.1 --port 8723 --no-access-log
  start amo env CRM_SIM=amo python -m uvicorn salesops.simulator:make_simulator --factory --host 127.0.0.1 --port 8724 --no-access-log
  start worker python -m salesops.worker
else
  unset REDIS_URL SIMULATOR_NETWORK
fi
start api python -m uvicorn salesops.app:create_app --factory --host 127.0.0.1 --port 8722 --no-access-log
start web node web/node_modules/next/dist/bin/next start web -H 127.0.0.1 -p 3722
for ((i=0;i<90;i++));do
  for pid in "${pids[@]}"; do
      if ! kill -0 "$pid" 2>/dev/null; then echo 'Service failed. See .data/*.log' >&2; exit 1; fi
  done
  if curl --noproxy '*' -fsS http://127.0.0.1:8722/health >/dev/null 2>&1 && curl --noproxy '*' -fsS http://127.0.0.1:3722/api/health >/dev/null 2>&1;then
    echo 'SalesOps → http://127.0.0.1:3722'
    if (( $# )); then "$@"; exit $?; fi
    wait -n
    exit $?
  fi
  sleep .5
done
echo 'Startup timeout. See .data/*.log' >&2
exit 1
