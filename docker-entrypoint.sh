#!/bin/sh
set -e

if [ "${AUTO_CREATE_TABLES:-false}" != "true" ]; then
  echo "Aplicando migrations do Alembic..."
  alembic upgrade head
fi

exec uvicorn profit_bi.main:app \
  --host 0.0.0.0 \
  --port "${PORT:-8000}" \
  --workers "${WEB_CONCURRENCY:-2}"
