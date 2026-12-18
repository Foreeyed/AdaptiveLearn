#!/bin/sh
set -eu
cd "$(dirname "$0")/.."

# No application .env, shared network, published ports or persistent volumes.
project="adaptive-test-$(openssl rand -hex 8)"
TEST_DB_PASSWORD=$(openssl rand -hex 24)
export TEST_DB_PASSWORD
compose() {
    docker compose --env-file /dev/null -p "$project" -f docker-compose.test.yml "$@"
}
test_sql() {
    compose exec -T db-test psql -XAt -v ON_ERROR_STOP=1 -U adaptive_test -d adaptive_test -c "$1"
}
trap 'compose down' EXIT
trap 'exit 1' INT TERM
compose build migrations tests
compose up -d --wait --wait-timeout 60 db-test
compose run --rm --no-deps migrations sh -ec '
    python -m alembic upgrade head
    python -m alembic current --check-heads
    python -m alembic check
    python -m alembic downgrade base
'
remaining=$(test_sql "
    SELECT count(*) FROM pg_tables
    WHERE schemaname = 'public' AND tablename <> 'alembic_version'")
test "$remaining" = 0
echo "Downgrade verified: no application tables"
compose run --rm --no-deps migrations sh -ec '
    python -m alembic upgrade head
    python -m alembic check
'
# Rolling back the course domain must preserve access data.
test_sql "INSERT INTO audit_logs (id, created_at, action, entity_type)
          VALUES (gen_random_uuid(), now(), 'migration_probe', 'test')"
compose run --rm --no-deps migrations python -m alembic downgrade 0004_assessment
test "$(test_sql "SELECT count(*) FROM pg_tables WHERE schemaname='public' AND tablename <> 'alembic_version'")" = 16
compose run --rm --no-deps migrations python -m alembic downgrade 0001_access
test "$(test_sql "SELECT count(*) FROM audit_logs WHERE action = 'migration_probe'")" = 1
test "$(test_sql "SELECT count(*) FROM pg_tables WHERE schemaname='public' AND tablename <> 'alembic_version'")" = 7
compose run --rm --no-deps migrations python -m alembic upgrade head
compose run --rm --no-deps migrations sh -ec '
    python -m alembic upgrade head
    python -m alembic current --check-heads
    python -m alembic check
'
preserved=$(test_sql "SELECT count(*) FROM audit_logs WHERE action = 'migration_probe'")
test "$preserved" = 1
echo "Repeated upgrade preserved the audit row"
compose run --rm --no-deps tests
