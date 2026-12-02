#!/bin/sh
set -eu

if [ "${COUNTERSIGN_BOOTSTRAP_DB:-0}" = 1 ]; then
  alembic upgrade head
  python -m infra.seed
fi

exec uvicorn apps.api.main:app_from_environment --factory --host 0.0.0.0 --port "${PORT:-8000}"
