#!/usr/bin/env bash
# Автотесты. По умолчанию на SQLite; для PostgreSQL:
#   TEST_DATABASE_URL=postgresql+asyncpg://user:pass@localhost/shopbot_test ./scripts/test.sh
# (DATABASE_URL из .env тесты не трогают, чтобы случайно не очистить рабочую базу)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv
fi
.venv/bin/python -m pip install -q -r backend/requirements-dev.txt
cd backend
exec ../.venv/bin/python -m pytest -q "$@"
