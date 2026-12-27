# Release of the Prompt Studio: comparisons before and after

A procedure for the server: count and back up the comparisons, release, check,
and go back if needed. `scripts/release_check.sh` carries out the checks. It ends
with "GO" or with "STOP" and the reason; there is nothing in between.

**It was not run on the production server.** What only the server can answer is
marked with **(server)**.

| Step | Who or what | Goes on only if |
|---|---|---|
| 1. Merge the pull request into `dev` | owner | the CI of the pull request has passed |
| 2. `release_check.sh before` | on the server | it ends with "GO" |
| 3. Copy the folder with the backup to another machine | owner | the checksums match there |
| 4. Merge `dev` into `main` | owner; this deploys by itself once the CI has passed (`.github/workflows/deploy.yml`) | the deployment has ended without an error |
| 5. `release_check.sh after` | on the server | it ends with "GO"; otherwise see "Going back" |
| 6. Look at the site | owner | the Prompt Studio, a template and a tool page work in both languages |

Nobody should write in the Studio between step 2 and step 5, or real edits show up
as differences.

## What is needed

- **the pull request is merged into `dev`.** Until then the two files below do not
  exist there, and `git` stops with "fatal: path …". Nothing can be
  prepared earlier; merging into `dev` does not deploy
- the project folder and the virtual environment of the site **(server: as in
  `~/deploy_mentoroai.sh`)**, with the settings the site uses
- `git`, `curl`, `tar`, `sha256sum` and the PostgreSQL programs `psql`, `pg_dump`,
  `pg_restore`, `createdb`, `dropdb`, not older than the database server
- room for a copy of the database, twice, and of all media
- an account that may create a database, for the trial restore. If the account of
  the site may not **(server)**, name another one, or better another PostgreSQL
  server, with `RESTORE_PGUSER`, `RESTORE_PGPASSWORD`, `RESTORE_PGHOST` and
  `RESTORE_PGPORT`. Do not give the account of the site more rights for this.

## Before the release

The present release has neither the script nor `comparison_archive`. Both files
run with it from outside the project. Nothing is deployed or checked out for that.
In the project folder on the server:

```bash
unset RELEASE
git fetch origin dev &&
git cat-file -e origin/dev:scripts/release_check.sh &&
git cat-file -e origin/dev:compare/management/commands/comparison_archive.py &&
mkdir -p ~/release-tools &&
git show origin/dev:scripts/release_check.sh > ~/release-tools/release_check.sh &&
git show origin/dev:compare/management/commands/comparison_archive.py > ~/release-tools/comparison_archive.py &&
bash ~/release-tools/release_check.sh before https://www.mentoro-ai.com
```

Copy the block as a whole: the `&&` end it at the first error. Without a "GO" at the
end nothing is prepared, whatever else was printed.

It writes to `~/prompt-studio-release`, or to the folder in `RELEASE`. The folder
must not exist yet, so an earlier backup is never overwritten, and it must lie
outside of everything the web server delivers. Only you can read it: it holds
unpublished texts and personal data.

| It does | It stops if |
|---|---|
| inventory of all comparisons, texts, entries, versions, images with checksums, links and rights | the command fails |
| calls every former public address | the site does not answer, or an address gives anything but 200, or 404 for an archived comparison |
| `pg_dump` of the whole database | it fails, is older than the server, or a table of comparisons is missing |
| archive of all media, compared with the originals file by file | one file is missing or different, also because it changed meanwhile: then repeat |
| trial restore into a new database, and a comparison of its content with the inventory | the database cannot be created, the restore fails, or one comparison, version or image differs |
| checksums, then the file `before.ok` | |

**The trial restore cannot hit another database.** Its name is new each time:
`restore_check_<time>_<process>_<random>`. `createdb` refuses a name that exists,
and then the script ends without deleting anything. Only a database that the
script has created itself is deleted, also after an error. If deleting fails, it
says which one is left over.

"STOP" at any point: do not release. Correct the reason, choose a new folder with
`RELEASE=…`, and run it again from the beginning.

After "GO", copy the folder to another machine **(server)** and run
`sha256sum -c before.ok` there.

## After the release

```bash
bash ~/release-tools/release_check.sh after https://www.mentoro-ai.com
```

| It checks | It stops if |
|---|---|
| that "before" was completed and the backup is unchanged | `before.ok` is missing or a checksum differs |
| that another commit is installed and no migration is open | the old release still runs |
| every comparison, version and image against the inventory | one is missing, new or different; it names each |
| the rights of the groups Author and Editor | one of them still has rights for comparisons |
| the former addresses | one does not answer 410 |
| eight other pages, both sitemaps, two security headers of the Prompt Studio | one is wrong |

Reasons that need no going back:

- **A group still has rights:** `manage.py migrate` did not run in the deployment
  **(server)**. It sets the groups whenever it runs, even without a new migration.
  Run it, then check again. The group Admin keeps its rights, and the Studio
  refuses comparisons for every role all the same.
- **A former address answers 200:** a cache in front of the server holds it
  **(server)**. Empty it for `/de/compare/` and `/en/compare/`.
- **A header is missing:** a proxy replaces it. The protection of the editor is
  weaker until that is corrected.

## Going back

**When:** a comparison differs and nobody can explain it, the site or the Prompt
Studio fails, or other public pages answer with errors.

1. Revert the release on `main` with a pull request. The CI deploys the revert as
   it deploys anything else. Quicker, by hand: deploy the commit in
   `old-commit.txt` with the usual steps, including `npm run build`,
   `compilemessages`, `collectstatic` and the restart **(server)**.
2. `python manage.py migrate`. It has no migration to undo; it gives the groups
   Author and Editor their rights for comparisons back.
3. `bash ~/release-tools/release_check.sh back https://www.mentoro-ai.com` compares
   content, rights and addresses with the state before the release.

**No data has to be restored.** The release adds no migration and writes to no
comparison. Content edited after the release stays. `prepare_rollback`
([STUDIO.md](STUDIO.md)) is not needed: it is for a release before the MentoroAI
Studio.

**The backup is the last resort,** only if data were really damaged, and a
decision of the owner: restoring it loses everything written since. Restore it into
a new database with a new name, check that, and only then point the site to it.
Keep the damaged database.

Prompts that visitors stored on their devices are not touched by going back. The
old release does not read them; they work again after the next release.

When the release is accepted, delete the folder on the server and the copy.

## Rehearsal

`e2e/rehearse-release.sh` carries out all three steps on a developer's machine, with
demo data, from `5962d75` (`main` before this release) to the working tree and back.
In between it makes 17 things fail, one at a time, and checks each time that the
script stops without "GO" and that exactly the same databases exist as before.
Among them: the name of the trial database is taken, it cannot be created, backup,
restore, media archive or inventory fail, the restored content differs, the backup
was damaged later, the fetched program is empty. It accepts only a PostgreSQL server on the same machine and
follows the same rule for its own databases.
