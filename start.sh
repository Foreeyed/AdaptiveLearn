#!/bin/sh
# Start the local Compose stack from any directory.
set -eu
cd "$(dirname "$0")"

case "${1:-}" in
    --demo) exec ./scripts/demo.sh up ;;
    '') ;;
    *) echo "Использование: ./start.sh [--demo]" >&2; exit 2 ;;
esac

if ! docker compose version >/dev/null 2>&1 || ! docker info >/dev/null 2>&1; then
    echo "Запустите Docker Desktop или Docker Engine с Compose v2." >&2
    exit 1
fi

if [ ! -e .env ]; then
    project=${COMPOSE_PROJECT_NAME:-adaptive-learning}
    volumes=$(docker volume ls -q --filter "label=com.docker.compose.project=$project" \
        --filter "label=com.docker.compose.volume=postgres_data")
    if [ -n "$volumes" ]; then
        echo "У проекта $project уже есть том PostgreSQL. Восстановите его .env перед запуском." >&2
        exit 1
    fi
    password=$(openssl rand -hex 24)
    secret=$(openssl rand -hex 32)
    tmp=$(mktemp .env.XXXXXXXX)
    trap 'rm -f "$tmp"' EXIT
    sed -e "s/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$password/" \
        -e "s/^AUTH_SECRET=.*/AUTH_SECRET=$secret/" .env.example > "$tmp"
    ln "$tmp" .env
    echo "Создан локальный .env. Сохраните его вместе с данными проекта."
fi

compose() { docker compose --env-file .env -f docker-compose.yml "$@"; }
compose build backend frontend
compose up -d --wait postgres
# Only migrate the internal Compose service, without exposing credentials in argv.
compose run --rm -T --no-deps backend python - <<'PY'
import os
from alembic import command
from alembic.config import Config
from app.core.config import settings

url = settings.sqlalchemy_url
if settings.app_env == "production" or url.host != "postgres":
    raise SystemExit("Автозапуск доступен только для локального PostgreSQL в Compose.")
os.environ["ALEMBIC_DATABASE_URL"] = url.render_as_string(hide_password=False)
command.upgrade(Config("alembic.ini"), "head")
PY

compose up -d --wait
# Resolve upstream addresses again after a backend or frontend rebuild.
compose exec -T nginx nginx -s reload
compose exec -T nginx wget -qO /dev/null http://127.0.0.1/api/v1/ready
port=$(compose port nginx 80 | head -n 1)
echo "AdaptiveLearn запущен — http://localhost:${port##*:}"
