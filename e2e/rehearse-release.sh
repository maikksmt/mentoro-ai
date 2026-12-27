#!/usr/bin/env bash
# Carries out docs/RELEASE_PROMPT_STUDIO.md with the demo data: the old release,
# this working tree, and back again. Then it makes the steps fail one by one and
# checks that nothing is released and nothing foreign is deleted.
#
#   e2e/rehearse-release.sh [old commit]
#
# Needs PostgreSQL on this machine and `npm ci`. The databases have new names;
# one that exists already ends the run and stays as it is. At the end exactly
# those are deleted that this run has created.
set -Eeuo pipefail

new="$(cd "$(dirname "$0")/.." && pwd)"
work="$(mktemp -d)"
id="$(date +%s)_$$_$RANDOM"
port="${E2E_PORT:-8021}"
site="http://localhost:$port"
database="${REHEARSAL_DATABASE:-rehearsal_${id}_e2e}"
taken="taken_${id}_e2e"
old="$work/old"
tools="$work/tools"
export PGHOST="${POSTGRES_HOST:-localhost}" PGPORT="${POSTGRES_PORT:-5432}"
export PGUSER="${POSTGRES_USER:-postgres}" PGPASSWORD="${POSTGRES_PASSWORD:-postgres}"
export DJANGO_SETTINGS_MODULE=e2e.settings E2E_MEDIA_ROOT="$work/media"
export E2E_DATABASE_URL="postgresql://$PGUSER:$PGPASSWORD@$PGHOST:$PGPORT/$database"
created=()
server=""

fail() { echo "FAILED: $1" >&2; exit 1; }
trap 'echo "FAILED: line $LINENO" >&2' ERR

finish() {
    cd "$new"
    stop_site
    [ ! -d "$old" ] || git worktree remove --force "$old" || true
    for name in "${created[@]}"; do dropdb "$name" || echo "The database $name is left over." >&2; done
    rm -rf "$work"
}
trap finish EXIT

create() {   # Only a database that did not exist is remembered, and so deleted later.
    createdb "$1"
    created+=("$1")
}

start_site() {
    python manage.py runserver "$port" --noreload > "$work/server.log" 2>&1 &
    server=$!
    for _ in $(seq 60); do
        kill -0 "$server" 2> /dev/null || { cat "$work/server.log" >&2; fail "the site does not start"; }
        curl -fs -o /dev/null "$site/accounts/login/" && return
        sleep 0.5
    done
    fail "the site does not answer"
}

stop_site() {
    [ -n "$server" ] || return 0
    kill "$server" 2> /dev/null || true
    wait "$server" 2> /dev/null || true
    server=""
}

check() { RELEASE="$work/release" "$tools/release_check.sh" "$1" "$site"; }

databases() { psql -d postgres -XAtc "select datname from pg_database order by 1"; }

# A command that takes the place of a real one for one case.
replace() {   # replace <command> <script>
    printf '#!/usr/bin/env bash\n%s\n' "$2" > "$work/bin/$1"
    chmod +x "$work/bin/$1"
}

# The step has to end with an error, without its "ok" and without touching any database.
refuses() {   # refuses <what> <expected message> <before|after> [variable=value …]
    local what="$1" message="$2" step="$3" result="$work/case-$RANDOM$RANDOM" earlier
    shift 3
    if [ "$step" = after ]; then cp -r "$work/release" "$result"; rm -f "$result/after.ok"; fi
    earlier="$(databases)"
    if env PATH="$work/bin:$PATH" RELEASE="$result" "$@" "$tools/release_check.sh" "$step" "${address:-$site}" > "$work/case.log" 2>&1; then
        cat "$work/case.log" >&2; fail "$what: the step went through"
    fi
    grep -qF -- "$message" "$work/case.log" || { cat "$work/case.log" >&2; fail "$what: another error than expected"; }
    if grep -q '^GO' "$work/case.log" || [ -e "$result/$step.ok" ]; then fail "$what: released all the same"; fi
    [ "$(databases)" = "$earlier" ] || fail "$what: the databases are not the same as before"
    rm -rf "${work:?}/bin/"*
    echo "refused  $what"
}

case "$PGHOST" in localhost | 127.0.0.1 | ::1 | /*) ;; *) fail "only with PostgreSQL on this machine, not on $PGHOST" ;; esac
create "$database"
mkdir "$E2E_MEDIA_ROOT" "$tools" "$work/bin"
cp "$new/scripts/release_check.sh" "$new/compare/management/commands/comparison_archive.py" "$tools/"
git -C "$new" worktree add --quiet --detach "$old" "${1:-5962d75}"
ln -s "$new/node_modules" "$old/node_modules"

echo "== The old release, $(git -C "$old" rev-parse --short HEAD)"
cd "$old"
python manage.py compilemessages -v 0
python manage.py migrate --noinput -v 0 2> /dev/null
python manage.py shell -v 0 -c 'from e2e import demo_data, showcase; demo_data.create(); showcase.create()'
# One comparison embeds an image, so that its file is checked as well.
python manage.py shell -v 0 -c '
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from compare.models import Comparison
name = default_storage.save("rehearsal.png", ContentFile(b"image"))
text = Comparison.objects.order_by("pk").first().translations.first()
type(text).objects.filter(pk=text.pk).update(body=f"{text.body}<img src=\"/media/{name}\" alt=\"\">")'
start_site
check before

echo "== Failures before the release"
create "$taken"
psql -d "$taken" -qXc "create table keep (id int); insert into keep values (1)"
real="$(command -v pg_restore)"
refuses "the name for the trial restore is taken" "already exists" before RESTORE_DATABASE="$taken"
[ "$(psql -d "$taken" -XAtc 'select count(*) from keep')" = 1 ] || fail "the foreign database was changed"
refuses "the trial restore names the database of the site" "must not use the database of the site" before RESTORE_DATABASE="$database"
replace createdb 'echo "createdb: permission denied" >&2; exit 1'
replace dropdb "touch '$work/dropped'; exit 1"
refuses "the database cannot be created" "permission denied" before
[ ! -e "$work/dropped" ] || fail "something was deleted although nothing had been created"
replace pg_dump "[ \"\$1\" = --version ] && { echo 'pg_dump (PostgreSQL) 99.0'; exit; }; echo 'pg_dump: broken' >&2; exit 1"
refuses "the backup fails" "pg_dump: broken" before
replace pg_dump "echo 'pg_dump (PostgreSQL) 9.6'"
refuses "pg_dump is older than the server" "is older than the server" before
replace pg_restore "[ \"\$1\" = --list ] && exec '$real' \"\$@\"; echo 'pg_restore: broken' >&2; exit 1"
refuses "the restore fails" "pg_restore: broken" before
replace pg_restore "'$real' \"\$@\" || exit; [ \"\$1\" = --list ] || for word in \"\$@\"; do case \"\$word\" in --dbname=*) psql -qX -d \"\${word#*=}\" -c \"update compare_comparison_translation set title = 'other'\" ;; esac; done"
refuses "the restored content is different" "Not the same as before" before
replace tar 'echo "tar: broken" >&2; exit 2'
refuses "the media cannot be saved" "tar: broken" before
address=http://localhost:1 refuses "the site does not answer" "curl:" before
cp "$tools/comparison_archive.py" "$work/archive.py"
echo 'raise RuntimeError("inventory broken")' > "$tools/comparison_archive.py"
refuses "the inventory fails" "inventory broken" before
: > "$tools/comparison_archive.py"   # what a failed "git show … > file" leaves behind
refuses "the inventory program is empty" "missing or empty" before
cp "$work/archive.py" "$tools/comparison_archive.py"
sum="$(sha256sum "$work/release/before.dump")"
if check before > "$work/case.log" 2>&1; then fail "an earlier backup was overwritten"; fi
[ "$(sha256sum "$work/release/before.dump")" = "$sum" ] || fail "an earlier backup was changed"
echo "refused  the folder of an earlier backup is used again"
refuses "the old release is still installed" "the old release is still installed" after
stop_site

echo "== The new release, $(git -C "$new" rev-parse --short HEAD) and the working tree"
cd "$new"
python manage.py compilemessages -v 0
start_site
refuses "the rights were not renewed" "Author still has rights" after
python manage.py migrate --noinput -v 0 2> /dev/null
check after

echo "== Failures after the release"
mv "$work/release/before.ok" "$work/before.ok"
refuses "the backup was not completed" "was not completed" after
mv "$work/before.ok" "$work/release/before.ok"
cp "$work/release/before.dump" "$work/before.dump"
echo x >> "$work/release/before.dump"
refuses "the backup was damaged later" "before.dump: FAILED" after
mv "$work/before.dump" "$work/release/before.dump"
psql -d "$database" -qXc "update compare_comparison_translation set title = title || ' '"
refuses "a comparison has changed" "Not the same as before" after
psql -d "$database" -qXc "update compare_comparison_translation set title = left(title, -1)"
stop_site

echo "== Back to the old release, same database"
cd "$old"
python manage.py migrate --noinput -v 0 2> /dev/null
start_site
check back

[ "$(databases | grep -c "$id")" = 2 ] || fail "a database of this run is left over"
echo "Passed"
