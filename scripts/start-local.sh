#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")/.."
if [ "${1:-}" = "--demo" ]; then export PAYGUARD_DEMO=1; fi
(cd frontend && npm run build)
cd backend
exec ../.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port "${PAYGUARD_PORT:-8000}" --no-access-log
