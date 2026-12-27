# Browser tests of the Studio

They play the editorial cycle in a real browser: an author writes, an editor
reviews, visitors look at the site. `flows.js` and `blueprints.js` check it,
`screenshots.js` takes pictures for a design review.

## Running

Needed: the project's Python environment, PostgreSQL, Node, and once

```bash
npm install --no-save playwright && npx playwright install chromium
```

(Playwright is no dependency of the project; `--no-save` keeps it that way. A
global installation works too: `export NODE_PATH=$(npm root -g)`.)

```bash
e2e/run.sh                              # all flows, about a minute
e2e/run.sh screenshots /tmp/pictures    # the pictures; add names to take only some
e2e/run.sh serve                        # the site with demo data, to click through
```

`run.sh` uses a database and a media folder of its own and never touches the
development data. The database (`mentoroai_e2e`, or what `E2E_DATABASE_URL`
names) is created when missing and **emptied at every start**; names that do
not end in `_e2e` are refused. The port is 8010 (`E2E_PORT`).

People and content are invented and described in `demo_data.py`.

## The flows

1. A new guide with sections, moved by keyboard, and a link found by search
2. Everything is there after reopening
3. The text editor keeps `h1` out, uses the site's styles, has all its tools
4. An image is uploaded and placed in the text with a description
5. A second language leaves the first alone
6. Leaving with unsaved changes asks first
7. The preview shows the draft with its image
8. Submit, feedback, second attempt, approval
9. Publishing puts it on the site
10. The next draft stays invisible on the page, in lists, on the homepage and in search
11. An earlier version comes back as a draft
12. Two tabs do not overwrite each other
13. Readers, other editors and visitors stay outside; editors do not reach the Django Admin

Blueprints (`blueprints.js`):

1. The library shows all 17 and filters them
2. A block goes where the cursor was; text, selection, undo and redo
3. Editing a block, a new line in a checklist, text above and below, removing
4. Every content type and every editor, new rows included, in German and English
5. All 17 survive saving and reopening
6. Examples hold the content back
7. An image from the library, with its description
8. The same blocks in editor, preview, review and on the site
9. 1280, 820, 390 and 320 pixels; contrast in both themes
10. An image without a description is held back, a decorative one is not

Every flow also fails when the author's browser console reports an error.
