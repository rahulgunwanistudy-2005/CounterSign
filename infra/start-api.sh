#!/bin/sh
set -eu

if [ "${COUNTERSIGN_BOOTSTRAP_DB:-0}" = 1 ]; then
  alembic upgrade head
  python -m infra.seed
fi

# No access log: download links carry a token in the path.
exec uvicorn apps.api.main:app_from_environment --factory \
  --host 0.0.0.0 --port "${PORT:-8000}" --no-access-log
