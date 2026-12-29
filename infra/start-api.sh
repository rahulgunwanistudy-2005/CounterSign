#!/bin/sh
set -eu

if [ "${COUNTERSIGN_BOOTSTRAP_DB:-0}" = 1 ]; then
  alembic upgrade head
  # Stores, plus a few real sales and reports on a new demo database (simulator only).
  python -m infra.seed --sales
fi

# No access log: download links carry a token in the path.
exec uvicorn apps.api.main:app_from_environment --factory \
  --host 0.0.0.0 --port "${PORT:-8000}" --no-access-log
