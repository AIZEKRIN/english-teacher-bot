#!/bin/sh
set -eu
if [ "${USE_ALEMBIC:-false}" = "true" ]; then
  echo "Running Alembic migrations..."
  alembic upgrade head
fi
exec python -m src.main
