#!/usr/bin/env bash
# Inventory, backup and checks around the release of the Prompt Studio.
# docs/RELEASE_PROMPT_STUDIO.md explains when to run what.
#
#   release_check.sh before <https://domain>   inventory, backup, trial restore
#   release_check.sh after  <https://domain>   comparisons, rights, addresses
#   release_check.sh back   <https://domain>   the same after going back
#
# Run it in the project folder, with the virtual environment active. Next to it
# has to lie comparison_archive.py. It only reads the database of the site. The
# one thing it creates in PostgreSQL is a database for the trial restore, and it
# deletes only that one, and only if it has created it itself.
#
# RELEASE           folder for the results, must not exist yet for "before"
# RESTORE_DATABASE  name for the trial restore instead of a random one
# RESTORE_PGHOST, RESTORE_PGPORT, RESTORE_PGUSER, RESTORE_PGPASSWORD
#                   another server or account for the trial restore
set -Eeuo pipefail
umask 077

tools="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RELEASE="${RELEASE:-$HOME/prompt-studio-release}"
created=""

stop() { echo "STOP: $1" >&2; exit 1; }
trap 'echo "STOP: line $LINENO failed. Do not release." >&2' ERR
trap 'drop_restored || echo "The database $created is left over. Delete it by hand." >&2' EXIT

# Django with the settings of the project. MODE and FILE: see comparison_archive.py.
# With CHECK_DATABASE it looks into the restored database instead.
inventory() {   # inventory <output|compare> <file>
    TOOLS="$tools" MODE="$1" FILE="$2" python manage.py shell -v 0 -c '
import os, runpy
from pathlib import Path
from django.core.management import call_command
from django.db import connection
if os.environ.get("CHECK_DATABASE"):
    connection.close()
    connection.settings_dict.update(
        NAME=os.environ["CHECK_DATABASE"], HOST=os.environ["PGHOST"], PORT=os.environ["PGPORT"],
        USER=os.environ["PGUSER"], PASSWORD=os.environ["PGPASSWORD"])
command = runpy.run_path(os.path.join(os.environ["TOOLS"], "comparison_archive.py"))["Command"]()
call_command(command, **{os.environ["MODE"]: Path(os.environ["FILE"])})'
}

# From the settings, so that the password is in no command and no process list.
read_connection() {
    local found
    found="$(python manage.py shell -v 0 -c '
import shlex
from django.conf import settings
from django.db import connection
found = connection.get_connection_params()
for name, key in {"PGHOST": "host", "PGPORT": "port", "PGUSER": "user", "PGPASSWORD": "password",
                  "PGDATABASE": "dbname", "PGSSLMODE": "sslmode"}.items():
    if found.get(key):
        print(f"export {name}={shlex.quote(str(found[key]))}")
print(f"MEDIA={shlex.quote(str(settings.MEDIA_ROOT))}")')"
    eval "$found"
    [ -n "${PGDATABASE:-}" ] || stop "the settings name no PostgreSQL database"
    [ -d "$MEDIA" ] || stop "the media folder $MEDIA does not exist"
}

# "<status> <address>" for every former address of a comparison.
addresses() {   # addresses <https://domain> <file>
    local path status
    python -c 'import json, sys; print(*json.load(open(sys.argv[1]))["addresses"], sep="\n")' "$RELEASE/before.json" > "$RELEASE/addresses.txt"
    [ -s "$RELEASE/addresses.txt" ] || stop "the inventory names no address"
    : > "$2"
    while read -r path; do
        status="$(curl -sS --max-time 30 -o /dev/null -w '%{http_code}' "$1$path")"
        echo "$status $path" >> "$2"
    done < "$RELEASE/addresses.txt"
}

use_restore_server() {
    export PGHOST="${RESTORE_PGHOST:-${PGHOST:-}}" PGPORT="${RESTORE_PGPORT:-${PGPORT:-5432}}"
    export PGUSER="${RESTORE_PGUSER:-${PGUSER:-}}" PGPASSWORD="${RESTORE_PGPASSWORD:-${PGPASSWORD:-}}"
}

drop_restored() {
    [ -n "$created" ] || return 0
    (use_restore_server; dropdb "$created") || return 1
    created=""
}

# Reads the backup back into a database of its own and compares everything.
restore() {
    local name="${RESTORE_DATABASE:-restore_check_$(date +%Y%m%d%H%M%S)_$$_$RANDOM}"
    [ "$name" != "$PGDATABASE" ] || stop "the trial restore must not use the database of the site"
    # createdb refuses a name that exists. Only what it has created is deleted.
    (use_restore_server; createdb "$name")
    created="$name"
    (
        use_restore_server
        pg_restore --no-owner --no-privileges --no-comments --exit-on-error --dbname="$name" "$RELEASE/before.dump"
        CHECK_DATABASE="$name" inventory compare "$RELEASE/before.json" > "$RELEASE/restored.txt"
    )
    drop_restored
}

before() {
    local tables server client
    for command in python git curl psql createdb dropdb pg_dump pg_restore tar sha256sum; do
        command -v "$command" > /dev/null || stop "$command is not installed"
    done
    [ -s "$tools/comparison_archive.py" ] || stop "comparison_archive.py is missing or empty in $tools. Fetch it again"
    mkdir "$RELEASE" || stop "$RELEASE exists. Keep it and choose another folder with RELEASE=…"
    git rev-parse HEAD > "$RELEASE/old-commit.txt"

    echo "1. Inventory"
    read_connection
    inventory output "$RELEASE/before.json" > "$RELEASE/before.txt"
    cat "$RELEASE/before.txt"
    addresses "$1" "$RELEASE/addresses-before.txt"
    cat "$RELEASE/addresses-before.txt"
    # 404 is a comparison that was archived. Anything else means the site or the address is wrong.
    if grep -vE '^(200|404) ' "$RELEASE/addresses-before.txt"; then stop "these addresses do not answer as expected"; fi
    grep -q '^200 ' "$RELEASE/addresses-before.txt" || stop "no address of a comparison answers 200"

    echo "2. Backup"
    server="$(psql -XAtqc 'show server_version_num')"
    client="$(pg_dump --version)"
    [[ "$client" =~ ([0-9]+) ]]
    [ "${BASH_REMATCH[1]}" -ge "$((server / 10000))" ] || stop "$client is older than the server ($server)"
    pg_dump --format=custom --file="$RELEASE/before.dump"
    pg_restore --list "$RELEASE/before.dump" > "$RELEASE/before.list"
    tables="$(grep -c 'TABLE DATA public compare_' "$RELEASE/before.list" || true)"
    [ "$tables" = 4 ] || stop "the backup holds $tables instead of 4 tables of comparisons"
    tar -czf "$RELEASE/media.tar.gz" -C "$(dirname "$MEDIA")" "$(basename "$MEDIA")"
    # Reads the archive again and compares every file with the original.
    tar -dzf "$RELEASE/media.tar.gz" -C "$(dirname "$MEDIA")"

    echo "   Trial restore"
    restore
    (cd "$RELEASE" && sha256sum old-commit.txt before.json before.txt addresses-before.txt before.dump media.tar.gz > checksums.txt)
    mv "$RELEASE/checksums.txt" "$RELEASE/before.ok"
    echo "GO: inventory and backup are complete and could be read back: $RELEASE"
    echo "Copy that folder to another machine before you merge the release into main."
}

checked_before() {
    [ -f "$RELEASE/before.ok" ] || stop "$RELEASE/before.ok is missing: \"before\" was not completed"
    (cd "$RELEASE" && sha256sum --quiet -c before.ok)
}

after() {
    local path status group
    checked_before
    rm -f "$RELEASE/after.ok"
    [ "$(git rev-parse HEAD)" != "$(cat "$RELEASE/old-commit.txt")" ] || stop "the old release is still installed"

    echo "3. Comparisons"
    python manage.py migrate --check
    inventory compare "$RELEASE/before.json" > "$RELEASE/after.txt"
    tail -n 1 "$RELEASE/after.txt"

    echo "4. Rights"
    for group in Author Editor; do
        grep "rights of group $group: none" "$RELEASE/after.txt" || stop "$group still has rights for comparisons"
    done

    echo "5. Addresses"
    addresses "$1" "$RELEASE/addresses-after.txt"
    if grep -v '^410 ' "$RELEASE/addresses-after.txt"; then stop "these former addresses do not answer 410"; fi
    for path in /de/ /en/ /de/prompt-studio/ /en/prompt-studio/ /de/prompts/ /en/prompts/ /de/guides/ /de/catalog/; do
        status="$(curl -sS --max-time 30 -o /dev/null -w '%{http_code}' "$1$path")"
        [ "$status" = 200 ] || stop "$path answers $status"
    done
    for path in /de/sitemap.xml /en/sitemap.xml; do
        curl -fsS --max-time 60 -o "$RELEASE/sitemap.xml" "$1$path"
        grep -q '/prompt-studio/' "$RELEASE/sitemap.xml" || stop "the Prompt Studio is missing in $path"
        if grep -q '/compare/' "$RELEASE/sitemap.xml"; then stop "$path still lists comparisons"; fi
    done
    curl -fsS --max-time 30 -o /dev/null -D "$RELEASE/headers.txt" "$1/de/prompt-studio/"
    grep -qi "^content-security-policy:.*connect-src 'none'" "$RELEASE/headers.txt" || stop "the content security policy is missing"
    grep -qi '^cross-origin-opener-policy: same-origin-allow-popups' "$RELEASE/headers.txt" || stop "the opener policy is missing"
    date > "$RELEASE/after.ok"
    echo "GO: the release is in order"
}

back() {
    checked_before
    [ "$(git rev-parse HEAD)" = "$(cat "$RELEASE/old-commit.txt")" ] || echo "Note: this is another commit than before, as after a revert."
    inventory compare "$RELEASE/before.json" > "$RELEASE/back.txt"
    tail -n 1 "$RELEASE/back.txt"
    grep 'rights of' "$RELEASE/before.txt" > "$RELEASE/rights-before.txt"
    grep 'rights of' "$RELEASE/back.txt" > "$RELEASE/rights-back.txt"
    diff "$RELEASE/rights-before.txt" "$RELEASE/rights-back.txt" || stop "the rights differ. Did \"migrate\" run?"
    addresses "$1" "$RELEASE/addresses-back.txt"
    diff "$RELEASE/addresses-before.txt" "$RELEASE/addresses-back.txt" || stop "the addresses answer differently"
    echo "GO: everything is as before the release"
}

[[ $# = 2 && "$1" =~ ^(before|after|back)$ && "$2" =~ ^https?://[^/]+$ ]] || stop "usage: release_check.sh before|after|back https://domain"
[ -f manage.py ] || stop "run this in the project folder"
"$1" "$2"
