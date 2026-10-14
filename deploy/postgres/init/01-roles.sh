#!/bin/sh
# Runs once, when the PostgreSQL data volume is first initialised.
#
# POSTGRES_USER (mv_owner) owns the schema and runs migrations.
# mv_app is the runtime role used by the API: it gets only the table
# privileges each migration grants (e.g. INSERT/SELECT only on audit_logs).
set -eu

psql -v ON_ERROR_STOP=1 \
     -v app_password="$MV_APP_DB_PASSWORD" \
     -v db_name="$POSTGRES_DB" \
     --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'EOSQL'
CREATE ROLE mv_app LOGIN PASSWORD :'app_password';
GRANT CONNECT ON DATABASE :"db_name" TO mv_app;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO mv_app;
EOSQL
