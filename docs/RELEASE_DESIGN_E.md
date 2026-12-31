# Release of the new design, and the way back

For the owner. **Nothing here has been run on the production server.** What only the server can answer
is marked with **(server)**.

The release changes templates, styles, scripts, pictures and one Python package. It contains **no
migration** and changes no stored text, so it can be taken back by going back to the old code.

| Step | Who or what | Goes on only if |
|---|---|---|
| 1. Merge the replacement of bleach (`fix/replace-bleach`) into `dev` | owner | CI, Security and Browser tests have passed |
| 2. Merge the design (`feature/rebranding`) into `dev` | owner | the same three on the latest commit; wording of the licences approved |
| 3. Questions to the live database (below) | on the server | no result, or every result looked at |
| 4. Backup of the database, note of the present commit | on the server | both exist |
| 5. Merge `dev` into `main` | owner. **This deploys by itself** as soon as the CI has passed (`.github/workflows/deploy.yml`) | the deployment has ended without an error |
| 6. Look at the site | owner | the list below is fine |

Merging into `dev` does not deploy. The branch of the design contains the first one by a merge, so
the second pull request gets smaller by itself once the first is in `dev`. **Merge the first one with
a merge commit.** After a squash, git no longer recognises the commits; then merge `dev` into the
branch once before step 2.

## What the server has to do

`~/deploy_mentoroai.sh` is not in this repository **(server)**. It has to

- install `requirements.txt`: nh3 and tinycss2 are needed, otherwise the site does not start
- run `compilemessages` and `collectstatic --noinput`, **without `--clear`**: pages in the caches of
  browsers and e-mails already sent still ask for the old files
- restart the processes of the web server, and those of the scheduled commands if they run all the time

`static/css/output.css` is in the repository; the server does not need Node.

## Questions to the live database

They only read. Stop if you are not sure which database you are connected to.

**1. Texts whose output changes with the new sanitizer.** The queries are in
[`RICHTEXT.md`](RICHTEXT.md#nh3-instead-of-bleach-december-2026).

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

- home, tools, a tool, a guide, the Prompt Studio, search, history of AI, account: in German and
  English, light and dark, on a computer and a phone
- a published article with a table, with code, with a picture beside text and with several boxes
- sign in, the Studio with the editor, save a draft
- cookie dialog in a private window: before consent no request to Google
- `/ops/seo-check/` or `manage.py seo_check`: no new message
- one password e-mail to yourself
- page source: `og:image` ends in `og-de.….png`, the logo of the organisation in `logo-512.….png`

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

At once, on `main`:

```bash
git revert -m 1 <merge commit of step 5>
```

Pushed to `main` by the owner, this deploys the old version by itself once the CI has passed. The
server has to install `requirements.txt` again, because the old version needs bleach.

- **Stored content** needs nothing: neither the design nor nh3 writes anything different into the
  database. Texts saved in the meantime are read by the old version like all others.
- **Only the design** can be taken back by reverting its merge into `dev` and releasing again. The
  replacement of bleach then stays.
- Before the design is released a second time, the revert has to be reverted, otherwise git thinks
  the changes are already there.
- Old files under `/static/` are still there if `collectstatic` ran without `--clear`.
