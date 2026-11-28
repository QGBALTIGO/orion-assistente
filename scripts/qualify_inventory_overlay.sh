#!/bin/sh
set -eu
test "$(pwd)" = /srv/app
# All state lives inside this build stage, never on the production network.
DB_DIR=/tmp/inventory-local-postgres
DB_SOCKET=/tmp/inventory-local-socket
PG_BIN=/usr/lib/postgresql/16/bin
mkdir -p "$DB_DIR" "$DB_SOCKET"
chown postgres:postgres "$DB_DIR" "$DB_SOCKET"
runuser -u postgres -- "$PG_BIN/initdb" -D "$DB_DIR" --auth-local=trust --auth-host=scram-sha-256 --no-locale --encoding=UTF8 >/dev/null
runuser -u postgres -- "$PG_BIN/pg_ctl" -D "$DB_DIR" -l "$DB_DIR/server.log" -o "-h 127.0.0.1 -p 55432 -k $DB_SOCKET" -w start
trap 'runuser -u postgres -- "$PG_BIN/pg_ctl" -D "$DB_DIR" -m fast -w stop >/dev/null || true' EXIT
redis-server --bind 127.0.0.1 --port 56379 --save '' --appendonly no --daemonize yes --pidfile /tmp/inventory-test-redis.pid
psql -h "$DB_SOCKET" -p 55432 -U postgres -d postgres -v ON_ERROR_STOP=1 -c 'CREATE DATABASE orion_inventory_e2e'
# These credentials are exclusively for the ephemeral database in this image build.
psql -h "$DB_SOCKET" -p 55432 -U postgres -d orion_inventory_e2e -v ON_ERROR_STOP=1 \
  -v db_name=orion_inventory_e2e -v runtime_password=inventory-ci-runtime-only \
  -v migrator_password=inventory-ci-migrator-only -v support_password=inventory-ci-support-only \
  -f /tmp/inventory-test-roles.sql
export APP_DATABASE_URL=postgresql+asyncpg://app_runtime:inventory-ci-runtime-only@127.0.0.1:55432/orion_inventory_e2e
export MIGRATION_DATABASE_URL=postgresql+psycopg://app_migrator:inventory-ci-migrator-only@127.0.0.1:55432/orion_inventory_e2e
export SUPPORT_DATABASE_URL=postgresql+asyncpg://app_support:inventory-ci-support-only@127.0.0.1:55432/orion_inventory_e2e
export REDIS_URL=redis://127.0.0.1:56379/15
export REQUIRE_POSTGRES_TESTS=1 PANEL_EMAIL_ENABLED=0 PANEL_EMAIL_LIVE_SEND=0
export SUPPORT_API_TOKEN=synthetic-inventory-test-token-never-use-in-production
python -m alembic upgrade 0119_delivery_invite_email
python -m pytest -q -ra -o cache_dir=/tmp/inventory-pytest \
  tests/integration/test_delivery_catalog_postgres.py \
  tests/integration/test_delivery_orders_postgres.py \
  tests/integration/test_delivery_payments_postgres.py \
  tests/integration/test_delivery_order_containers_postgres.py \
  -k 'not test_catalog_in_real_panel_at_required_widths'
printf 'inventory_postgresql_tests_passed\n' > /tmp/orion-inventory-qualified
