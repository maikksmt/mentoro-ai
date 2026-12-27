#!/usr/bin/env bash
# Carries out docs/RELEASE_PROMPT_STUDIO.md with the demo data: the old release,
# the backup, this working tree, and back again. Uses two databases of its own
# and deletes both at the end. Needs PostgreSQL and `npm ci`.
#
#   e2e/rehearse-release.sh [old commit]
set -euo pipefail

new="$(cd "$(dirname "$0")/.." && pwd)"
export RELEASE="$(mktemp -d)"
old="$RELEASE/old" port=8021
export PGHOST="${POSTGRES_HOST:-localhost}" PGPORT="${POSTGRES_PORT:-5432}"
export PGUSER="${POSTGRES_USER:-postgres}" PGPASSWORD="${POSTGRES_PASSWORD:-postgres}"
server="postgresql://$PGUSER:$PGPASSWORD@$PGHOST:$PGPORT"
export DJANGO_SETTINGS_MODULE=e2e.settings E2E_MEDIA_ROOT="$RELEASE/media"
export E2E_DATABASE_URL="$server/rehearsal_e2e"
pid=""

finish() {
  cd "$new"
  [ -z "$pid" ] || kill "$pid" 2>/dev/null || true
  git -C "$new" worktree remove --force "$old" 2>/dev/null || true
  dropdb --if-exists --force rehearsal_e2e
  dropdb --if-exists --force restore_check_e2e
  rm -rf "$RELEASE"
}
trap finish EXIT

fail() { echo "FAILED: $1" >&2; exit 1; }

inventory() {
  MODE="$1" FILE="$2" python manage.py shell -v 0 -c '
import os, runpy
from pathlib import Path
from django.core.management import call_command
command = runpy.run_path(os.path.join(os.environ["RELEASE"], "comparison_archive.py"))["Command"]()
call_command(command, **{os.environ["MODE"]: Path(os.environ["FILE"])})'
}

# Every former address must answer with the given status.
addresses() {
  python manage.py runserver "$port" --noreload >"$RELEASE/server.log" 2>&1 &
  pid=$!
  for _ in $(seq 60); do curl -fs -o /dev/null "localhost:$port/accounts/login/" && break; sleep 0.5; done
  local count=0 path status
  while read -r path; do
    status="$(curl -s -o /dev/null -w '%{http_code}' "localhost:$port$path")"
    [ "$status" = "$1" ] || fail "$path answers $status instead of $1"
    count=$((count + 1))
  done < <(python -c 'import json, os; print(*json.load(open(os.environ["RELEASE"] + "/before.json"))["addresses"], sep="\n")')
  kill "$pid"; wait "$pid" 2>/dev/null || true; pid=""
  echo "$count former addresses answer $1"
}

createdb rehearsal_e2e
mkdir "$E2E_MEDIA_ROOT"
git -C "$new" worktree add --quiet --detach "$old" "${1:-5962d75}"
ln -s "$new/node_modules" "$old/node_modules"
cp "$new/compare/management/commands/comparison_archive.py" "$RELEASE/"

echo "== The old release, $(git -C "$old" rev-parse --short HEAD)"
cd "$old"
python manage.py compilemessages -v 0
python manage.py migrate --noinput -v 0 2>/dev/null
python manage.py createcachetable
python manage.py shell -v 0 -c 'from e2e import demo_data, showcase; demo_data.create(); showcase.create()'
# One comparison embeds an image, so that its file is checked as well.
python manage.py shell -v 0 -c '
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from compare.models import Comparison
name = default_storage.save("rehearsal.png", ContentFile(b"image"))
text = Comparison.objects.order_by("pk").first().translations.first()
type(text).objects.filter(pk=text.pk).update(body=f"{text.body}<img src=\"/media/{name}\" alt=\"\">")'

echo "== 1. Inventory with the old code"
inventory output "$RELEASE/before.json" | tee "$RELEASE/before.txt"
grep -q "rights of group Author: add_comparison" "$RELEASE/before.txt" || fail "authors had no rights before"
addresses 200

echo "== 2. Backup, read back into a second database"
pg_dump --format=custom --file="$RELEASE/before.dump" rehearsal_e2e
[ "$(pg_restore --list "$RELEASE/before.dump" | grep -c 'TABLE DATA public compare_')" = 4 ] || fail "tables are missing"
tar -czf "$RELEASE/media.tar.gz" -C "$RELEASE" media
tar -tzf "$RELEASE/media.tar.gz" | grep -q rehearsal.png || fail "the image is missing in the backup"
createdb restore_check_e2e
pg_restore --no-owner --no-privileges --exit-on-error --dbname=restore_check_e2e "$RELEASE/before.dump"
cd "$new"
E2E_DATABASE_URL="$server/restore_check_e2e" python manage.py comparison_archive --compare "$RELEASE/before.json" | tail -1

echo "== 3. to 5. The new release, $(git rev-parse --short HEAD) and the working tree"
python manage.py migrate --noinput -v 0 2>/dev/null
python manage.py migrate --check
python manage.py comparison_archive --compare "$RELEASE/before.json" | tee "$RELEASE/after.txt" | tail -1
for group in Author Editor; do
  grep "rights of group $group: none" "$RELEASE/after.txt" || fail "$group still has rights"
done
addresses 410

echo "== 6. Back to the old release, same database"
cd "$old"
python manage.py migrate --noinput -v 0 2>/dev/null
inventory compare "$RELEASE/before.json" >"$RELEASE/back.txt"
tail -1 "$RELEASE/back.txt"
diff <(grep "rights of" "$RELEASE/before.txt") <(grep "rights of" "$RELEASE/back.txt") && echo "The rights are as before"
addresses 200
echo "Passed"
