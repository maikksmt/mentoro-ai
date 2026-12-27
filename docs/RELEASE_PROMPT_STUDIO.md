# Release of the Prompt Studio: comparisons before and after

A procedure for the server: count and back up the comparisons, release, check,
and go back if needed. Every step was carried out against `5962d75` (the state of
`main` before this release) and this branch with the demo data; `e2e/rehearse-release.sh`
repeats that. **It was not run on the production server.** What only the server can
answer is marked with **(server)**.

A push to `main` deploys by itself once the CI has passed
(`.github/workflows/deploy.yml`). So steps 1 and 2 come **before** the release is
merged into `main`.

Steps 1 to 5 change nothing in the database or the media. Nobody should write in
the Studio between step 1 and step 3, or real edits show up as differences.

## Preparation

`comparison_archive` is part of the new release. The file also runs with the old
one, from outside the project. Nothing is deployed or checked out for that.

In the project folder on the server **(server: folder and virtual environment as
in `~/deploy_mentoroai.sh`)**:

```bash
umask 077                                  # the files hold drafts: only you can read them
export RELEASE=~/release-prompt-studio     # outside the project folder
mkdir -p "$RELEASE"
git rev-parse HEAD | tee "$RELEASE/old-commit.txt"
git fetch origin dev
git show origin/dev:compare/management/commands/comparison_archive.py > "$RELEASE/comparison_archive.py"

inventory() {   # inventory <output|compare> <file>
  MODE="$1" FILE="$2" python manage.py shell -v 0 -c '
import os, runpy
from pathlib import Path
from django.core.management import call_command
command = runpy.run_path(os.path.join(os.environ["RELEASE"], "comparison_archive.py"))["Command"]()
call_command(command, **{os.environ["MODE"]: Path(os.environ["FILE"])})'
}
```

## 1. Inventory before the release

```bash
inventory output "$RELEASE/before.json" | tee "$RELEASE/before.txt"
```

It prints the number of comparisons, texts, entries, published snapshots,
versions and embedded images, the content that links to them, and who has rights.
The file holds all of it in full, with a checksum for each image. "image without a
file" names an image that is already missing today.

The former public addresses must answer 200 now:

```bash
addresses() {   # addresses <https://domain>
  python -c 'import json, os; print(*json.load(open(os.environ["RELEASE"] + "/before.json"))["addresses"], sep="\n")' |
    while read -r path; do echo "$(curl -s -o /dev/null -w '%{http_code}' "$1$path") $path"; done
}
addresses https://<domain> | tee "$RELEASE/addresses-before.txt"
```

An address that answers something else already was not public before.

## 2. Backup of database and media

The connection comes from the settings of the project, so the password appears
neither in the command nor in the process list.

```bash
eval "$(python manage.py shell -v 0 -c '
import shlex
from django.conf import settings
from django.db import connection
found = connection.get_connection_params()
for name, key in {"PGHOST": "host", "PGPORT": "port", "PGUSER": "user", "PGPASSWORD": "password",
                  "PGDATABASE": "dbname", "PGSSLMODE": "sslmode"}.items():
    if found.get(key):
        print(f"export {name}={shlex.quote(str(found[key]))}")
print(f"export MEDIA={shlex.quote(str(settings.MEDIA_ROOT))}")')"

pg_dump --format=custom --file="$RELEASE/before.dump"
pg_restore --list "$RELEASE/before.dump" | grep "TABLE DATA public compare_"
tar -czf "$RELEASE/media.tar.gz" -C "$(dirname "$MEDIA")" "$(basename "$MEDIA")"
tar -tzf "$RELEASE/media.tar.gz" | wc -l
(cd "$RELEASE" && sha256sum before.json before.dump media.tar.gz > checksums.txt)
```

The second command must list four tables of `compare`. `pg_dump` must not be older
than the database server **(server)**. All media are saved, not only those of
comparisons: they share one folder.

A backup counts once it could be read back. Into a second, empty database, never
into the one in use:

```bash
createdb restore_check                     # needs the right to create databases
pg_restore --no-owner --no-privileges --exit-on-error --dbname=restore_check "$RELEASE/before.dump"
psql -d restore_check -Atc "select count(*) from compare_comparison"
dropdb restore_check                       # only this copy
```

The number must be the one from step 1. Copy the folder to another machine
**(server)**.

**Go on only if** step 1 ended without an error, the backup could be read back and
the copy exists.

## 3. Comparisons after the release

After the release has been merged and deployed:

```bash
git rev-parse HEAD                         # the new commit
python manage.py migrate --check && echo "no migration is open"
python manage.py comparison_archive --compare "$RELEASE/before.json" | tee "$RELEASE/after.txt"
```

It must end with "Unchanged". Otherwise it fails and names every comparison,
version or image that is missing, new or different. Rights and links are printed,
but not compared, because the release changes the rights on purpose.

## 4. Rights

The same output must say:

```text
rights of group Author: none
rights of group Editor: none
```

The group Admin keeps its rights; the Studio refuses comparisons for every role
all the same. A line "rights of account …" is a right somebody gave to a single
account. The release leaves it alone, and it does not open anything in the Studio.

If the two groups still have rights, `manage.py migrate` did not run in the
deployment **(server)**. The groups are set whenever it runs, even without a new
migration: `python manage.py migrate`.

## 5. Old addresses and the rest of the site

```bash
addresses https://<domain>                 # every line: 410
for path in /de/ /en/ /de/prompt-studio/ /en/prompt-studio/ /de/prompts/ /en/prompts/ /de/guides/ /de/catalog/; do
  echo "$(curl -s -o /dev/null -w '%{http_code}' "https://<domain>$path") $path"
done                                       # every line: 200
curl -sL https://<domain>/sitemap.xml | grep -c /compare/       # 0
curl -sI https://<domain>/de/prompt-studio/ | grep -i -E 'content-security-policy|cross-origin-opener'
```

If an old address still answers 200, a cache in front of the server holds it
**(server)**: empty it for `/de/compare/` and `/en/compare/`. The last command must
show both headers; if a proxy replaces them, the protection of the editor is weaker.

## 6. Going back

**When:** step 3 reports a difference nobody can explain, the site or the Prompt
Studio fails, or old and other public pages answer with errors.

1. Revert the release on `main` with a pull request. The CI deploys the revert as
   it deploys anything else. Quicker, by hand: deploy the commit in
   `old-commit.txt` with the usual steps, including `npm run build`,
   `compilemessages`, `collectstatic` and the restart **(server)**.
2. `python manage.py migrate`. It has no migration to undo; it gives the groups
   Author and Editor their rights for comparisons back.
3. `inventory compare "$RELEASE/before.json"` must say "Unchanged", and
   `addresses https://<domain>` must give what `addresses-before.txt` says.

**No data has to be restored.** The release adds no migration and writes to no
comparison. Content edited after the release stays. `prepare_rollback`
([STUDIO.md](STUDIO.md)) is not needed: it is for a release before the MentoroAI
Studio.

**The backup is the last resort,** only if data were really damaged, and a
decision of the owner: restoring it loses everything written since. Restore it into
a new database, check that with step 3, and only then point the site to it. Keep
the damaged database.

Prompts that visitors stored on their devices are not touched by going back. The
old release does not read them; they work again after the next release.

Keep the folder until the release is accepted. It holds unpublished texts and
personal data: delete it afterwards, on the server and in the copy.
