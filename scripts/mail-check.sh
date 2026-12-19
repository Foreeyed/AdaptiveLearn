#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
case "$QA_PROJECT" in adaptive-qa-??????????) ;; *) exit 2 ;; esac
compose(){ docker compose -p "$QA_PROJECT" -f docker-compose.demo.yml --env-file /dev/null "$@"; }
umask 077
tmp=$(mktemp -d)
trap 'rm -f "$tmp/key" "$tmp/cert" "$tmp/config"; rmdir "$tmp"' EXIT
cat > "$tmp/config" <<'CONFIG'
[req]
distinguished_name=subject
prompt=no
x509_extensions=ext
[subject]
CN=localhost
[ext]
subjectAltName=IP:127.0.0.1
basicConstraints=CA:true
CONFIG
openssl req -x509 -newkey rsa:2048 -nodes -days 1 -config "$tmp/config" -keyout "$tmp/key" -out "$tmp/cert" 2>/dev/null
TEST_CERT=$(cat "$tmp/cert")
TEST_KEY=$(cat "$tmp/key")
export TEST_CERT TEST_KEY
compose exec -T postgres createdb -U demo adaptive_mail
ALEMBIC_DATABASE_URL="postgresql+psycopg://demo:$DEMO_DB_PASSWORD@postgres:5432/adaptive_mail"
export ALEMBIC_DATABASE_URL
compose run --rm --no-deps -T -e ALEMBIC_DATABASE_URL backend python -m alembic upgrade head
compose run --rm --no-deps -T -e POSTGRES_DB=adaptive_mail -e DEMO_PASSWORD -e TEST_CERT -e TEST_KEY \
    -e SMTP_HOST=127.0.0.1 -e SMTP_PORT=2525 -e SMTP_FROM=local@example.com backend python - < scripts/mail-check.py
