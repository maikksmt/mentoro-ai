#!/bin/bash
# An isolated local Studio with synthetic content for the evaluations of the
# editorial skills. Never touches development or production data.
#   PYTHON=… .claude/evals/serve.sh 8021          the Studio, until Ctrl+C
#   PYTHON=… .claude/evals/serve.sh 8021 check    start it, run checks.js, stop it
# Needs PostgreSQL as described in e2e/README.md. The database is emptied at every
# start; e2e/database.py refuses every address that is not a local *_e2e database.
set -euo pipefail
cd "$(dirname "$0")/../.."
PORT="${1:-8021}"
PYTHON="${PYTHON:-python}"
export PYTHON
# Always a database of its own: an address from the environment could belong to the browser tests.
export E2E_DATABASE_URL="${SKILLS_DATABASE_URL:-postgresql://postgres:postgres@localhost:5432/mentoroai_skills_${PORT}_e2e}"
# Emptying the database of a Studio that is still in use would spoil its results.
if (exec 3<>"/dev/tcp/127.0.0.1/$PORT") 2>/dev/null; then
    echo "Port $PORT is in use. Nothing was emptied." >&2
    exit 1
fi
E2E_MEDIA_ROOT="$(mktemp -d)"
export DJANGO_ENV=ci DJANGO_ALLOWED_HOSTS="*"
export E2E_MEDIA_ROOT DJANGO_SETTINGS_MODULE=e2e.settings
trap 'kill "${server:-}" 2>/dev/null || true; rm -rf "$E2E_MEDIA_ROOT" "$E2E_MEDIA_ROOT.log"' EXIT
"$PYTHON" e2e/create_database.py
"$PYTHON" manage.py migrate --noinput -v 0
"$PYTHON" manage.py flush --noinput -v 0
"$PYTHON" manage.py compilemessages -v 0
"$PYTHON" manage.py shell -v 0 -c "exec(open('.claude/evals/seed.py').read()); create()"
if [ "${2:-}" != check ]; then
    "$PYTHON" manage.py runserver "$PORT" --noreload
    exit
fi
"$PYTHON" manage.py runserver "$PORT" --noreload > "$E2E_MEDIA_ROOT.log" 2>&1 &
server=$!
for _ in $(seq 60); do
    curl -fs -o /dev/null "http://localhost:$PORT/accounts/login/" && break
    kill -0 $server 2>/dev/null || { cat "$E2E_MEDIA_ROOT.log"; exit 1; }
    sleep 0.5
done
node .claude/evals/checks.js "http://localhost:$PORT"
