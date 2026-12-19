#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
umask 077
mkdir -p .adaptive-demo
envfile=.adaptive-demo/settings
if [ ! -f "$envfile" ]; then
    {
        echo "DEMO_DB_PASSWORD=$(openssl rand -hex 24)"
        echo "DEMO_SECRET=$(openssl rand -hex 40)"
        echo "DEMO_PASSWORD=$(openssl rand -hex 16)"
    } > "$envfile"
fi
set -a
. "$envfile"
set +a
compose() {
    docker compose --env-file /dev/null -p adaptive-demo -f docker-compose.demo.yml "$@"
}
case "${1:-up}" in
    up)
        (umask 022; cd frontend && npm ci && npm run build)
        compose up -d --wait postgres
        compose build backend
        compose run --rm --no-deps backend python -m alembic upgrade head
        compose run --rm --no-deps -e DEMO_PASSWORD backend python -m app.cli seed-demo
        compose up -d --wait
        echo "http://127.0.0.1:${DEMO_PORT:-18180} · student@example.com · пароль в $envfile (DEMO_PASSWORD)"
        ;;
    down) compose down ;;
    *) echo "Use up or down" >&2; exit 2 ;;
esac
