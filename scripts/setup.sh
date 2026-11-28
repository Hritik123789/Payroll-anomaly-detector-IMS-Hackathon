#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")/.."
compose=false
demo=false
for option in "$@"; do
  case "$option" in
    --compose) compose=true ;;
    --demo) demo=true ;;
    *) printf 'Unknown option: %s\n' "$option" >&2; exit 2 ;;
  esac
done
if [ ! -f .env ]; then
  umask 077
  secret="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
  db_password="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
  demo_enabled=0
  if "$demo"; then demo_enabled=1; fi
  printf 'PAYGUARD_SECRET=%s\nPOSTGRES_PASSWORD=%s\nPAYGUARD_DEMO=%s\n' "$secret" "$db_password" "$demo_enabled" > .env
fi
if "$demo"; then export PAYGUARD_DEMO=1; fi
if "$compose"; then
  docker compose up -d --build
  if "$demo"; then docker compose exec -T backend python -m app.seed; fi
  printf '%s\n' 'Compose workspace available at http://127.0.0.1:8080'
  exit 0
fi
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements-dev.txt
(cd backend && ../.venv/bin/python -m alembic upgrade head)
if "$demo"; then (cd backend && ../.venv/bin/python -m app.seed --generate); fi
(cd frontend && npm ci)
printf '%s\n' 'Setup complete. Run sh scripts/start-local.sh to launch the workspace.'
