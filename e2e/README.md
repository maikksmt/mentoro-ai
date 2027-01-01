# Browser tests

They play what people do in a real browser: readers find and copy, an author
writes, an editor reviews, an administrator looks after tools and categories.
`readers.js`, `reading.js`, `glossary.js`, `ai-history.js`, `prompt-studio.js`, `flows.js`, `blueprints.js`, `editing.js` and `offline.js` check it,
`screenshots.js` takes pictures for a design review.

## Running

Needed: the project's Python environment, PostgreSQL, Node, and once

```bash
npm install --no-save playwright && npx playwright install chromium
```

(Playwright is no dependency of the project; `--no-save` keeps it that way. A
global installation works too: `export NODE_PATH=$(npm root -g)`.)

```bash
e2e/run.sh                              # all flows, about five minutes
e2e/run.sh flows "readers editing"      # only some parts
E2E_BROWSER=firefox e2e/run.sh          # another engine: firefox or webkit
e2e/run.sh screenshots /tmp/pictures    # the pictures; add names to take only some
e2e/run.sh serve                        # the site with demo data, to click through
```

`run.sh` uses a database and a media folder of its own and never touches the
development data. The database (`mentoroai_e2e`, or what `E2E_DATABASE_URL`
names) is created when missing and **emptied at every start**; names that do
not end in `_e2e`, other computers and addresses with options (`?dbname=…`) are refused. The port is 8010 (`E2E_PORT`).

People and content are invented and described in `demo_data.py`; `showcase.py`
adds long and varied content, among it a guide with all 17 blueprints.

On GitHub, `.github/workflows/browsers.yml` runs all parts with Chromium, Firefox
and WebKit for every pull request to `dev`.

`e2e/rehearse-release.sh` is not one of them: it carries out
[the release procedure](../docs/RELEASE_PROMPT_STUDIO.md) with the demo data and makes
its steps fail.

## The flows

133 for each browser: 25 readers, 14 reading, 12 glossary, 9 history of AI, 28 Prompt Studio, 17 editorial cycle, 10
blueprints, 9 long texts, 9 without a connection. The lists below sum them up.

Readers (`readers.js`):

1. Refusing cookies with one click, and the choice is kept
2. A newcomer reaches the starter guide; its outline leads through it
3. Guide and tool found by search and category; nothing found leads on
4. A prompt and an example in a guide are copied
5. Language and colours are switched and stay; the menus of language and
   account stay inside the screen, work with keyboard and touch and without JavaScript,
   and offer each role its own entries
6. The menu on a phone with the keyboard; a message blocks nothing
7. 18 pages at 320 to 1920 pixels; reading without JavaScript

Reading (`reading.js`):

1. The three reading views: what changes and what does not, on the next page, by keyboard, at
   320 pixels with text twice as large, in both colours, with blocked storage, without JavaScript
2. A linked term explained beside its link: mouse, touch, keyboard and focus, in the language of
   the page, not in headings and prompts, new tab, without JavaScript, 320 pixels with large text
3. Links in every kind of notice in both colours: contrast of text, underline and focus ring, also
   under the mouse

Glossary (`glossary.js`):

1. Results while typing: one request, one list, no outdated answer
2. Search, topic and letter together, undone at once, kept by "back"; nothing found
3. Keyboard; without JavaScript
4. An explanation from before the editor stays unchanged; a new one is written,
   undone, saved with the keyboard and online; examples are held back
5. Editor in English and in the dark; five widths, large text, contrast

History of AI (`ai-history.js`):

1. The outline leads to every chapter and marks it; on a phone it stays in reach
2. The timeline is narrowed with the keyboard and leads to the passage
3. A number leads to its source and back; the language is switched in place
4. Every picture arrives and none moves the text
5. Five widths and doubled text in both languages; contrast in light and dark
6. The whole page, filter included, without JavaScript

Prompt Studio (`prompt-studio.js`; add words of a flow's name to run only that one,
`node e2e/prompt-studio.js "variables"`, against `e2e/run.sh serve`):

1. From a task to a prompt; a hint is changed, applied, taken back, hidden
2. A pasted prompt is revised beside its original; order for an agent
3. Variables, export and import, tool and model, change of the area of use
4. A published template becomes a private copy; test note, new version, order
   for another AI
5. Nothing typed leaves the browser or is stored unasked; storing and deleting
6. Damaged and hostile files; no clipboard, no storage; leaving the page
7. Other public pages with analytics allowed, and other tabs, find no readable
   prompt; a page that opened the editor cannot reach into it
8. Deleting that fails is not reported as done; a deleted project does not come
   back from another tab; two tabs with the same project keep both states
9. Full lists and texts that were not applied yet are never lost silently
7. Keyboard, names and references, phone, 320 to 1440 pixels, both themes, large
   text, less motion, no JavaScript
8. Filter by tool, prompts on tool pages, menu, former comparison addresses

Long texts and reference data (`editing.js`):

1. Folded sections: open, remember, move, save, errors open them
2. The original beside the translation
3. The page stays still while editors start (Chromium only)
4. Plan, category and tag in the Studio; 12 pages at six widths

The editorial cycle (`flows.js`):

1. A new guide with sections, moved by keyboard, and a link found by search
2. Everything is there after reopening
3. The text editor keeps `h1` out, uses the site's styles, has all its tools
4. An image is uploaded and placed in the text with a description
5. A second language leaves the first alone
6. Leaving with unsaved changes asks first
7. The preview shows the draft with its image
8. Submit, feedback, second attempt, approval
9. A date for the publication is set, kept and removed
10. Publishing puts it on the site
11. The next draft stays invisible on the page, in lists, on the homepage and in search
12. An earlier version comes back as a draft
13. Two tabs do not overwrite each other
14. Readers, other editors and visitors stay outside; editors do not reach the Django Admin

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

Requests to Google are answered by the tests themselves, so that they never show
up in the statistics of the site.

Without a connection (`offline.js`; the browser talks to a proxy on port 8019 that the test cuts):

1. A public page shows help in its language; trying again and the return of the connection load it
2. 404, 410 and 500 stay what they are; accounts, newsletter, Studio, Prompt Studio and requests of scripts
   get no help page
3. Only the two help pages are ever kept, for visitors and signed-in people; a new version
   replaces the old one
4. Switched off, the worker removes itself; 320 pixels with large text, both colours; without service workers

Every flow also fails when the author's browser console reports an error.
