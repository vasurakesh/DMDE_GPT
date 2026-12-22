#!/bin/sh
# Runs once, when the database is created. The application's role may not change the schema.
set -eu
psql -v ON_ERROR_STOP=1 -v password="$(cat /run/secrets/db_app_password)" \
  -U "$POSTGRES_USER" -d "$POSTGRES_DB" <<'SQL'
CREATE ROLE dmdegpt_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD :'password';
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
SQL
