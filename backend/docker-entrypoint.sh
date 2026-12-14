#!/bin/sh
# Apply pending migrations, then start the command (FastAPI by default).
set -eu

alembic upgrade head

exec "$@"
