#!/bin/sh
# Fresh PostgreSQL volume for this invocation only. Never merge Compose files.
set -eu
cd "$(dirname "$0")/.."
umask 077
QA_PROJECT="adaptive-qa-$(openssl rand -hex 5)"
DEMO_PORT=${QA_PORT:-$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1])')}
DEMO_PASSWORD=$(openssl rand -hex 16)
DEMO_SECRET=$(openssl rand -hex 40)
DEMO_DB_PASSWORD=$(openssl rand -hex 24)
LOAD_USERS=${LOAD_USERS:-20}
export QA_PROJECT DEMO_PORT DEMO_PASSWORD DEMO_SECRET DEMO_DB_PASSWORD LOAD_USERS
compose(){ docker compose -p "$QA_PROJECT" --env-file /dev/null -f docker-compose.demo.yml "$@"; }
sql(){ compose exec -T postgres psql -U demo -d adaptive_demo -XAt -v ON_ERROR_STOP=1 -c "$1"; }
cleanup(){
    compose down -v
    case "$QA_PROJECT" in adaptive-qa-??????????)
        rm -rf ".adaptive-media/$QA_PROJECT" ".adaptive-backups/$QA_PROJECT" ;;
    esac
}
trap cleanup EXIT
trap 'exit 1' INT TERM
scripts/test-db.sh
(umask 022; cd frontend && npm ci && npm test && npm run build)
compose up -d --wait postgres
compose build backend
compose run --rm -T --no-deps backend python -m alembic upgrade head
for round in 1 2; do
    compose run --rm -T --no-deps -e DEMO_PASSWORD backend python -m app.cli seed-demo
    test "$(sql "SELECT count(*) FROM users WHERE is_demo")" = 6
    test "$(sql "SELECT count(*) FROM courses WHERE is_demo")" = 1
    test "$(sql "SELECT count(*) FROM test_attempts")" = 2
done
compose up -d --wait
node frontend/e2e/release.mjs
scripts/mail-check.sh
compose restart postgres
compose up -d --wait postgres
test "$(sql 'SELECT count(*) FROM course_completions')" = 1
compose exec -T -e QA_PROJECT -e DEMO_PASSWORD -e LOAD_USERS backend python - < scripts/load.py
scripts/restore-drill.sh
echo 'Release checks passed'
