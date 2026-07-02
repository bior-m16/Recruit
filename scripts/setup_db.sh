#!/usr/bin/env bash
# Creates (or recreates) a local Recruit database with the full schema and
# optional demo seed data.
#
#   ./scripts/setup_db.sh recruit_dev --seed     # dev database with demo data
#   ./scripts/setup_db.sh recruit_test           # bare schema (used by pytest)
#
# Requires a local Postgres where `sudo -u postgres psql` works (default
# Debian/Ubuntu cluster). Creates a `recruit_app` login role the backend uses.
set -euo pipefail

DB_NAME="${1:?usage: setup_db.sh <dbname> [--seed]}"
SEED="${2:-}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

PSQL="sudo -u postgres psql -v ON_ERROR_STOP=1"

$PSQL <<SQL
do \$\$
begin
  if not exists (select 1 from pg_roles where rolname = 'recruit_app') then
    -- Superuser in *local dev only*: stands in for Supabase's service-role
    -- connection (needs to write auth.users, bypass RLS, run trial-expiry
    -- updates). In production the backend uses the Supabase service key.
    create role recruit_app login password 'recruit_app' superuser;
  end if;
end
\$\$;
SQL

$PSQL -c "drop database if exists ${DB_NAME};"
$PSQL -c "create database ${DB_NAME} owner recruit_app;"

$PSQL -d "${DB_NAME}" -f "${REPO_ROOT}/scripts/local_supabase_scaffold.sql"

for f in "${REPO_ROOT}"/supabase/migrations/*.sql; do
  echo "applying $(basename "$f")"
  $PSQL -d "${DB_NAME}" -f "$f" > /dev/null
done

if [ "${SEED}" = "--seed" ]; then
  echo "applying seed.sql"
  $PSQL -d "${DB_NAME}" -f "${REPO_ROOT}/supabase/seed.sql" > /dev/null
fi

echo "done: postgresql://recruit_app:recruit_app@localhost:5432/${DB_NAME}"
