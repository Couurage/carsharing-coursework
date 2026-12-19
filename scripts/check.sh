#!/usr/bin/env bash
set -euo pipefail

DATABASE_URL="${DATABASE_URL:-postgresql://carsharing:carsharing@localhost:55450/carsharing}"
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f tests/verify_schema.sql
python3 -m compileall -q backend/app
