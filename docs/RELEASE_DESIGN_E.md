# Release of the new design, and the way back

For the owner. **Nothing here has been run on the production server.** What only the server can answer
is marked with **(server)**.

The release changes templates, styles, scripts, pictures and one Python package. It contains **no
migration** and changes no stored text, so it can be taken back by going back to the old code.

| Step | Who or what | Goes on only if |
|---|---|---|
| 1. Merge the replacement of bleach into `dev` | **done** on 31 December 2026: #287, `1da1114` | |
| 2. Merge the new `dev` into `feature/rebranding` and test that commit again | **done** on 31 December 2026 | the pull request shows no change to the sanitizer any more |
| 2a. Push `feature/rebranding`, open the pull request, merge it into `dev` | owner | CI, Security and Browser tests have passed on the latest commit; wording of the licences approved, because the push already makes the logo public |
| 3. Questions to the live database (below) | **done** on 31 December 2026: no text looks different, no class is missing | asked again if weeks pass until the release |
| 4. Backup of the database, note of the present commit | on the server | both exist |
| 5. Merge `dev` into `main` | owner. **This deploys by itself** as soon as the CI has passed (`.github/workflows/deploy.yml`) | the deployment has ended without an error |
| 6. Look at the site | owner | the list below is fine |

Merging into `dev` does not deploy, and no workflow runs there: the checks belong to the pull request.
**Merge with a merge commit.** After a squash the ways back below need the number of the squashed commit
without `-m 1`.

`dev` as it is now can also be released alone, before the design: it holds the replacement of bleach and
the handling of tools without an English name (#285). It changes no picture and no colour, and a problem
with either is then easier to tell apart.

## What the server has to do

`~/deploy_mentoroai.sh` is not in this repository **(server)**. It has to

- install `requirements.txt`: nh3 and tinycss2 are needed, otherwise the site does not start
- run `compilemessages` and `collectstatic --noinput`, **without `--clear`**: pages in the caches of
  browsers and e-mails already sent still ask for the old files
- restart the processes of the web server, and those of the scheduled commands if they run all the time

`static/css/output.css` is in the repository; the server does not need Node. The settings need no new
value. `manage.py migrate` finds nothing to do because of this release; to check beforehand:
`git diff --stat main...dev -- '*/migrations/*'` lists nothing.

To see whether the script does this, without running it: `grep -nE "pip|migrate|compilemessages|collectstatic|restart|reload" ~/deploy_mentoroai.sh` **(server)**.

## Questions to the live database

**Both were answered on 31 December 2026**, read-only and with the owner's approval: of 6,356 texts none looks
different, and of the 57 classes in them the stylesheet lacks only three that never had a rule. What follows
is for asking again. It only reads. Stop if you are not sure which database you are connected to.

**1. Texts whose output changes with the new sanitizer.** The owner has a script for this from the
design lab. It compares every stored text and prints numbers and places, never the texts. The queries
in [`RICHTEXT.md`](RICHTEXT.md#nh3-instead-of-bleach-december-2026) find the known differences without it.

**2. Texts with classes that are no longer in the stylesheet.** 538 classes had come from a forgotten
copy of the Tailwind program. No template and no blueprint uses them. This shows every class that a
published text uses:

```sql
SELECT DISTINCT c FROM (
  SELECT regexp_split_to_table(m[1], '\s+') AS c
  FROM guides_guidesection_translation, regexp_matches(body, 'class="([^"]*)"', 'g') AS m
) AS t ORDER BY c;
```

The same goes for the tables and columns named in `RICHTEXT.md`. Save the list on the server as
`classes.txt` and compare it in the project folder with the stylesheet:

```bash
python - <<'PY'
import re
css = open("static/css/output.css", encoding="utf-8").read()
known = {re.sub(r"\\(.)", r"\1", name) for name in re.findall(r"\.((?:\\.|[\w-])+)", css)}
print([c for c in open("classes.txt").read().split() if c not in known])
PY
```

If a class is missing that changes how a text looks, add it to the `@source inline` lines in
`assets/css/base.css` and build again. Names without any rule before (such as `mceNonEditable`) are fine.

## After the release

At once, about 20 minutes. Stop and go back if one of the points in bold fails.

| # | Look at | Right is |
|---|---|---|
| 1 | **`/de/` and `/en/`** in a private window | new header, right language, no error |
| 2 | Cookie dialog there, before any choice | the link opens the privacy policy in the language of the page; network view of the browser: no request to Google; "Only necessary" keeps it so |
| 3 | `/de/catalog/` and a tool, then the same in English | cards, filters, logos of the tools |
| 4 | **A guide, a practical example, a prompt template and the glossary**: one each with a table, with code, with a picture beside text and with several boxes | looks as before, nothing missing |
| 5 | **Prompt Studio**: write a task, copy, reload | the draft is still there |
| 6 | Search for "Prompt" in both languages | results with their kinds |
| 7 | **Sign in** from a page that needs it | you arrive on that page |
| 8 | **Studio**: open an old draft, change a word, save, look at the preview | saved, the rest of the text is unchanged |
| 9 | Page source of `/de/` | `og:image` ends in `og-de.….png`, the logo of the organisation in `logo-512.….png`; both addresses open |
| 10 | Network view on `/de/` | no 404; stylesheet, scripts and fonts come from `/static/` with a hash in the name |
| 11 | A phone, upright and across, light and dark | nothing runs out of the page |
| 12 | "Forgot your password?" for yourself | the mail arrives and is readable |
| 13 | **(server)** log of the web server since the release | no traceback, no more answers with 500 than before |
| 14 | `/ops/seo-check/` or `manage.py seo_check` | no new message |

The next day: the log once more, and whether `publish_scheduled` has run.

## Caches

| What | What happens |
|---|---|
| `/static/` | the names contain the content, so new pages load new files at once |
| Pages | are not cached |
| Offline page | its checksum is new; browsers replace it on their next visit |
| Tab icon | asked for by a hashed name; some browsers still show the old one for days |
| Icons on home screens | stay the old ones until somebody adds the page again |
| Previews in networks and messengers | stay for days or weeks. The Sharing Debugger of Facebook and the Post Inspector of LinkedIn fetch them again |
| Logo in Google's results | days to weeks |

## Going back

Stored content needs nothing in any of these cases. Neither the design nor the sanitizer writes
anything different into the database, and texts saved in the meantime are read by the old version like
all others. **Never play back the database backup for this**: it would delete what was written since.

Each way ends with a push to `main` by the owner, which deploys by itself once the CI has passed.

### 1. Take back the design, keep the new sanitizer

The usual case. Not by reverting the merge of step 5: that one contains both, and bleach would come
back with its open advisory.

```bash
git switch dev && git pull
git revert -m 1 <merge commit of the design, step 2a>
```

Then the usual way: pull request, CI, `dev` into `main`. The commit reverted here must be the merge of
the design, not one of its commits. Check before pushing:

```bash
grep -E "^(nh3|bleach|tinycss2)" requirements.in   # nh3 and tinycss2, no bleach
python manage.py test core.tests.test_richtext_contract core.tests.test_text
```

This way was tried in a throwaway copy on 31 December 2026: no conflict, and afterwards the files were
exactly those of `dev` after step 1, with nh3 and without bleach. It was tried again the same day with the
merge of #287 in place, and so was case 4: the files are then those of `main` before the release.

Before the design is released again, the revert has to be reverted, otherwise git thinks the changes
are already there.

### 2. A problem with the new sanitizer

| What happens | What to do |
|---|---|
| An allowed element or style is missing in a text | The text is safe in the database. Repair the rule in `core/richtext/contract.py` or `core/richtext/render.py`, with a test, and release. The design stays |
| Something gets through that must not | Release a stricter rule at once: take the element or attribute out of the contract. That hides a little too much for a while, which is the better mistake |
| A new advisory for nh3, ammonia or url | [`RICHTEXT.md`](RICHTEXT.md#the-libraries-inside-nh3) says what to look at. Usually: raise nh3 in `requirements.in`, `make pip-compile`, run the tests |
| The server cannot install nh3 | It stops the deployment before the restart, or the site does not start. Then case 4. Before the release: `pip download nh3==0.3.8 --no-deps` on the server **(server)** |

Going back to bleach is not among them. It has an open advisory and gets no more updates. If it is
unavoidable for a few hours, that is a decision of the owner, and it goes through case 4.

### 3. What caches still hold

- Pages are never cached, so everybody gets the old design with the next click.
- Old files under `/static/` are still there if `collectstatic` ran without `--clear`. The same goes
  the other way round: leave the files of the new design there as well.
- The offline page is replaced on the next visit, because its checksum changes again.
- Previews in networks and messengers, icons on home screens and the logo in Google's results lag
  behind by days or weeks. Nothing has to be done; the pictures keep working as long as the files stay.

### 4. The whole site as it was, at once

Only if the site does not work and there is no time to look for the cause:

```bash
git switch main && git pull
git revert -m 1 <merge commit of step 5>
```

This brings back **bleach with its open advisory**, and the server has to install `requirements.txt`
again. Drafts, accounts and articles stay as they are. As the very next step, release the replacement
of bleach again, alone: revert the revert on `dev`, then case 1.
