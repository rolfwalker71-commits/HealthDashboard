#!/bin/sh
# Wird von der PostgreSQL-Standardimage-Initialisierung einmalig bei leerem Datenverzeichnis ausgeführt.
# Legt die eingeschränkte Rolle `health_app` an, mit der die API arbeitet. Sie ist weder Superuser noch Besitzer
# und umgeht Row-Level Security NICHT. Migrationen, Worker und Backups verwenden die Besitzerrolle (POSTGRES_USER).
set -eu
: "${HEALTH_APP_DB_PASSWORD:?HEALTH_APP_DB_PASSWORD fehlt}"
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<SQL
CREATE ROLE health_app LOGIN PASSWORD '${HEALTH_APP_DB_PASSWORD}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
GRANT CONNECT ON DATABASE "${POSTGRES_DB}" TO health_app;
GRANT USAGE ON SCHEMA public TO health_app;
ALTER DEFAULT PRIVILEGES FOR ROLE "${POSTGRES_USER}" IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO health_app;
SQL
