#!/bin/bash
# An isolated local Studio with synthetic content for the evaluations of the
# editorial skills. Never touches development or production data.
#   PYTHON=… .claude/evals/serve.sh 8021        (stop with Ctrl+C)
# Needs PostgreSQL as described in e2e/README.md. The database is emptied at every start.
set -euo pipefail
cd "$(dirname "$0")/../.."
PORT="${1:-8021}"
PYTHON="${PYTHON:-python}"
export E2E_DATABASE_URL="${E2E_DATABASE_URL:-postgresql://postgres:postgres@localhost:5432/mentoroai_skills_${PORT}_e2e}"
E2E_MEDIA_ROOT="$(mktemp -d)"
export DJANGO_ENV=ci DJANGO_ALLOWED_HOSTS="*"
export E2E_MEDIA_ROOT DJANGO_SETTINGS_MODULE=e2e.settings
trap 'rm -rf "$E2E_MEDIA_ROOT"' EXIT
PYTHONPATH=. "$PYTHON" e2e/create_database.py
"$PYTHON" manage.py migrate --noinput -v 0
"$PYTHON" manage.py flush --noinput -v 0
"$PYTHON" manage.py compilemessages -v 0
"$PYTHON" manage.py shell -v 0 -c "exec(open('.claude/evals/seed.py').read()); create()"
"$PYTHON" manage.py runserver "$PORT" --noreload
