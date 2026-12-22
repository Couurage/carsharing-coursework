#!/usr/bin/env bash
set -euo pipefail

: "${DATABASE_URL:?Укажите URL отдельной тестовой базы данных}"
cd "$(dirname "$0")/.."

for test in verify_schema server_logic optimization; do
    psql "$DATABASE_URL" -X -v ON_ERROR_STOP=1 -f "tests/$test.sql"
done
python3 -m compileall -q backend/app
