#!/bin/bash
# Browser tests of website and Studio against a database of their own.
#   e2e/run.sh                      all flows; E2E_BROWSER=firefox or webkit
#                                   uses another engine
#   e2e/run.sh flows readers        only one part: readers, reading, glossary,
#                                   ai-history, prompt-studio, flows, blueprints, editing, offline
#   e2e/run.sh screenshots <dir>    screenshots of the important pages; names
#                                   after the folder select some of them
#   e2e/run.sh serve                only start the site with the demo data
set -euo pipefail
cd "$(dirname "$0")/.."

PORT="${E2E_PORT:-8010}"
PYTHON="${PYTHON:-python}"
export E2E_BASE_URL="http://localhost:$PORT"
export E2E_DATABASE_URL="${E2E_DATABASE_URL:-postgresql://postgres:postgres@localhost:5432/mentoroai_e2e}"
E2E_MEDIA_ROOT="$(mktemp -d)"
export E2E_MEDIA_ROOT
export DJANGO_SETTINGS_MODULE=e2e.settings

"$PYTHON" e2e/create_database.py
"$PYTHON" manage.py migrate --noinput -v 0
"$PYTHON" manage.py flush --noinput -v 0
"$PYTHON" manage.py compilemessages -v 0
"$PYTHON" manage.py shell -v 0 -c "from e2e.demo_data import create; create(); from e2e.showcase import create as showcase; showcase()"

"$PYTHON" manage.py runserver "$PORT" --noreload > "$E2E_MEDIA_ROOT.log" 2>&1 &
server=$!
trap 'kill $server 2>/dev/null; rm -rf "$E2E_MEDIA_ROOT"' EXIT
for _ in $(seq 60); do
    curl -fs -o /dev/null "$E2E_BASE_URL/accounts/login/" && break
    kill -0 $server 2>/dev/null || { cat "$E2E_MEDIA_ROOT.log"; exit 1; }
    sleep 0.5
done

case "${1:-flows}" in
    flows) for part in ${2:-readers reading glossary ai-history prompt-studio flows blueprints editing offline}; do node "e2e/$part.js" || failed=1; done; exit "${failed:-0}" ;;
    screenshots) node e2e/screenshots.js "${2:-e2e-screenshots}" "${@:3}" ;;
    serve) echo "$E2E_BASE_URL/de/studio/ (stop with Ctrl+C)"; wait $server ;;
    *) echo "Unknown: $1"; exit 2 ;;
esac
