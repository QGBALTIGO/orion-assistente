#!/usr/bin/env bash
# Run a command with fresh loopback-only PostgreSQL and Redis; no cloud credentials.
set -euo pipefail
if [[ $# == 0 ]]; then
  echo 'Usage: scripts/run_delivery_lab.sh python -m pytest tests/integration/...'
  exit 2
fi
cd "$(dirname "$0")/.."
pg_bin=${PG_BINDIR:-$(pg_config --bindir)}
redis_binary=${REDIS_SERVER:-redis-server}
# Keep the caller’s Python environment ahead of the directory containing Redis (often /usr/bin).
export PATH="$pg_bin:$PATH:$(dirname "$(command -v "$redis_binary")")"
lab_dir=$(mktemp -d)
cleanup() {
  if [[ -f "$lab_dir/redis.pid" ]]; then kill "$(cat "$lab_dir/redis.pid")" 2>/dev/null || true; fi
  "$pg_bin/pg_ctl" -D "$lab_dir/pg" -m fast -w stop >/dev/null 2>&1 || true
  rm -rf -- "$lab_dir"
}
trap cleanup EXIT
read -r pg_port redis_port < <(python - <<'PY'
import socket
with socket.socket() as a, socket.socket() as b:
    a.bind(("127.0.0.1",0))
    b.bind(("127.0.0.1",0))
    print(a.getsockname()[1], b.getsockname()[1])
PY
)
umask 077
lab_key=$(python -c 'import secrets; print(secrets.token_hex(20))')
echo "$lab_key" > "$lab_dir/password"
"$pg_bin/initdb" -D "$lab_dir/pg" -U postgres --no-locale --encoding=UTF8 --auth-local=trust --auth-host=scram-sha-256 --pwfile="$lab_dir/password" >"$lab_dir/init.log"
"$pg_bin/pg_ctl" -D "$lab_dir/pg" -l "$lab_dir/pg.log" -o "-p $pg_port -c listen_addresses=127.0.0.1 -c unix_socket_directories=''" -w start >/dev/null
PGPASSWORD="$lab_key" "$pg_bin/createdb" -U postgres -h 127.0.0.1 -p "$pg_port" barber_saas_e2e
PGPASSWORD="$lab_key" "$pg_bin/psql" -h 127.0.0.1 -p "$pg_port" -U postgres -d barber_saas_e2e \
  -v ON_ERROR_STOP=1 -v db_name=barber_saas_e2e -v runtime_password="$lab_key" -v migrator_password="$lab_key" \
  -v support_password="$lab_key" -f infra/postgres/init/001-roles.sql >"$lab_dir/roles.log"
"$redis_binary" --bind 127.0.0.1 --port "$redis_port" --save '' --appendonly no --dir "$lab_dir" \
  --logfile "$lab_dir/redis.log" --pidfile "$lab_dir/redis.pid" --daemonize yes
export APP_DATABASE_URL="postgresql+asyncpg://app_runtime:$lab_key@127.0.0.1:$pg_port/barber_saas_e2e"
export SUPPORT_DATABASE_URL="postgresql+asyncpg://app_support:$lab_key@127.0.0.1:$pg_port/barber_saas_e2e"
export MIGRATION_DATABASE_URL="postgresql+psycopg://app_migrator:$lab_key@127.0.0.1:$pg_port/barber_saas_e2e"
export REDIS_URL="redis://127.0.0.1:$redis_port/15"
export ORION_INTAKE_TEST_REDIS_URL="$REDIS_URL"
export SUPPORT_API_TOKEN="synthetic-only-$lab_key"
export REQUIRE_POSTGRES_TESTS=1 PANEL_EMAIL_ENABLED=0 PANEL_EMAIL_LIVE_SEND=0
unset RAILWAY_TOKEN RAILWAY_API_TOKEN OPENAI_API_KEY
for schema in alembic fiscal fleet; do
  if ! python -m alembic -n "$schema" upgrade head >>"$lab_dir/migrations.log" 2>&1; then
    tail -30 "$lab_dir/migrations.log"; exit 1
  fi
done
"$@"
