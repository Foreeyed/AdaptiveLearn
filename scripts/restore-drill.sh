#!/bin/sh
# Invoked by check-release.sh only. No application compose file or .env.
set -eu
cd "$(dirname "$0")/.."
case "$QA_PROJECT" in adaptive-qa-??????????) ;; *) exit 2 ;; esac
compose(){ docker compose -p "$QA_PROJECT" -f docker-compose.demo.yml --env-file /dev/null "$@"; }
sql(){ compose exec -T postgres psql -U demo -d "$1" -XAt -v ON_ERROR_STOP=1 -c "$2"; }
actor=$(sql adaptive_demo "SELECT id FROM users WHERE role='admin' AND is_demo")
backup(){ python3 scripts/backup.py --environment qa --admin "$actor" "$@"; }
media=".adaptive-media/$QA_PROJECT"
mkdir -p "$media/adaptive_demo" "$media/adaptive_restore"
echo original > "$media/adaptive_demo/example"
echo previous > "$media/adaptive_restore/example"
id=$(backup manual)
backup verify "$id"
teacher=$(sql adaptive_demo "SELECT id FROM users WHERE role='teacher' AND is_demo")
if python3 scripts/backup.py --environment qa --admin "$teacher" verify "$id"; then exit 1; fi
archive=".adaptive-backups/$QA_PROJECT/$id"
cp "$archive/database.dump" "$archive/saved"
echo damaged >> "$archive/database.dump"
if backup verify "$id"; then exit 1; fi
mv "$archive/saved" "$archive/database.dump"
cp "$archive/manifest.json" "$archive/saved"
sed 's/0011_backups/0010_completion/' "$archive/saved" > "$archive/manifest.json"
if backup verify "$id"; then exit 1; fi
mv "$archive/saved" "$archive/manifest.json"
test "$(sql adaptive_demo "SELECT count(*) FROM audit_logs WHERE action='backup.verify_failed' AND entity_id='$id'")" = 2
compose exec -T nginx touch /tmp/adaptive-maintenance
test "$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$DEMO_PORT/")" = 503
compose stop backend
compose exec -T postgres createdb -U demo -T adaptive_demo adaptive_restore
sql adaptive_restore "UPDATE courses SET title='Restore probe'"
if backup --drill --confirm "wrong:$id" restore "$id"; then exit 1; fi
backup --drill --confirm "adaptive_restore:$id" restore "$id"
test "$(sql adaptive_restore "SELECT count(*) FROM courses WHERE title='Restore probe'")" = 0
test "$(sql adaptive_restore "SELECT count(*) FROM course_completions")" = 1
test "$(sql adaptive_restore "SELECT count(*) FROM audit_logs WHERE action='backup.restore' AND entity_id='$id'")" = 1
test "$(sql adaptive_restore "SELECT status FROM backup_logs WHERE id='$id'")" = verified
test "$(cat "$media/adaptive_restore/example")" = original
test "$(find ".adaptive-backups/$QA_PROJECT" -name manifest.json | wc -l | tr -d ' ')" = 2
for round in 1 2 3 4 5 6 7 8; do
    python3 scripts/backup.py --environment qa automatic > /dev/null
done
test -f "$archive/manifest.json"
test "$(find ".adaptive-backups/$QA_PROJECT" -name manifest.json | wc -l | tr -d ' ')" = 9
echo 'Restore drill PASS: rotation, expected role, checksum, revision and confirmation refusals; independent database, media, completion, audit'
