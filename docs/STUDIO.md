# MentoroAI Studio

> Comparisons are retired since the Prompt Studio and no longer part of the
> Studio. Where the history below names them, it describes the state at the time.
> See [COMPARISONS_RETIREMENT.md](COMPARISONS_RETIREMENT.md).

MentoroAI Studio is where all editorial work happens: writing, translating,
reviewing, publishing, catalogue, glossary and media. It lives at `/de/studio/`
and `/en/studio/` and replaces the Django Admin for editorial work completely,
for every role.

The role and security contract comes from
[`BETA12_EDITORIAL_SECURITY_PLAN.md`](BETA12_EDITORIAL_SECURITY_PLAN.md). This
document describes how it is implemented.

---

## 1. Studio and Django Admin

| | Studio | Django Admin |
|---|---|---|
| Visitors, registered users | no | no |
| Author, Editor | according to role | no, not even with `is_staff` |
| Business admin (group `Admin`) | everything editorial | only with `is_staff`, technical models only |
| Superuser | everything editorial | technical models only |

The Django Admin keeps users and groups, accounts, social logins, newsletter,
scheduled tasks and sites. `mentoroai/admin_site.py` enforces both halves:

- models of the apps in `STUDIO_MANAGED_APPS` are never registered (filer and
  taggit ship their own admin and are unregistered after autodiscovery);
- `is_staff` alone does not open the admin. Somebody without a permission on any
  registered model is turned away, so authors and editors who still carry the
  flag from earlier stay out without their accounts being changed.

Do not add an `admin.py` for editorial content, catalogue, glossary or media.

## 2. Structure

| Layer | Where | Responsibility |
|---|---|---|
| Permission | `core/authz.py` | roles, ownership and the `content.*` rules; the only place that decides |
| Workflow | `core/editorial_workflow.py`, `core/editorial_actions.py`, `prompts/review_*.py` | row lock, outdated-page check, transition, revision, notification in one transaction |
| Content | `core/editorial_content.py`, `core/editorial_payload.py` | saving text, structure and relations as one change; fingerprint of the content |
| Published state | `core/live_structure.py`, `live_i18n`, `live_entries` | what visitors see, independent of the draft |
| Versions | `core/editorial_revisions.py`, `core/reversion_registration.py` | history, restore, recovery |
| Notifications | `core/editorial_notifications.py`, `core/models` | review results for the author, shown while they leave something to do |
| Lists and numbers | `studio/queries.py` | one queryset each for lists, dashboard, queue and badges |
| Forms and views | `studio/forms`, `studio/views` | input, messages, redirects |
| Display | `templates/studio`, `static/js/studio*.js`, `.studio-*` in `assets/css/base.css` and `input.css` | interface |

Decisions worth knowing before you change something:

- **Server-rendered, small scripts.** Templates, DaisyUI and Heroicons as in the
  rest of the project. Three scripts add theme and menu, form comfort and the
  rich text editor. No new dependency.
- **Explicit saving, no autosave.** A save creates a version and can reopen a
  review, so it must be a decision. `Ctrl/Cmd+S` saves, leaving with unsaved
  changes warns.
- **Long texts fold.** From four sections or tools on, the editor starts as a
  list of headings that can be opened, moved and searched at a glance. The fields
  stay in the form, so saving is not affected. What was open is remembered for
  the browser tab; a problem in a folded row opens it. Without JavaScript
  everything is open.
- **The original stays beside the translation.** From 1200px the reference takes
  the place of the settings, which apply to all languages and move below. Whether
  it is open is remembered in the browser.
- **Text fields are written in at full width.** Type and colours are those of the
  website, the line length is not; both previews (of the page and in the text editor)
  show the text as wide as the website does.
- **Editors get their space before they start** (`.studio-control`), so that the
  page does not jump. Their height is set in `studio-editor.js` and `base.css`;
  change both.
- **Pages know what they were based on.** Every form carries a token. If the
  content changed in the meantime, nothing is overwritten; the person sees the
  conflict and keeps their input.
- **Editing never changes the public page.** A change to approved or published
  content becomes a draft. Visitors keep the published version until the next
  publication, including sections, links and tools.
- **No language fallback while writing.** A missing translation is shown as
  missing. Interface language and content language are independent.
- **One rich text rule.** TinyMCE filters in the editor, every output passes the
  project's sanitizer. Stored text is never trusted.
- **The interface is private.** Studio pages are `noindex`, not cached, excluded
  in `robots.txt` and load neither analytics nor other external scripts. The
  preview renders the public template and therefore its htmx include.

## 3. Role matrix

| Action | Author own | Editor own | Editor foreign | Admin, superuser |
|---|---|---|---|---|
| See in lists, open, edit, translate | yes | yes | no | yes |
| Preview, changes, history, restore | yes | yes | no | yes |
| Submit, withdraw, publish, archive, reactivate | yes | yes | no | yes |
| Read the submitted version | – | – | only while in review | yes |
| Approve, request changes | no | no | only while in review | yes |
| Delete content or a language version | no | no | no | yes |
| Recover deleted content | yes | yes | no | yes |

- Foreign content of an author is always "not found". Without a role the Studio
  answers 403, without a login it leads to the login page.
- New content always belongs to the person who creates it. The author cannot be
  changed, also not by restoring a version.
- Requesting changes needs a reason.
- The review queue lists foreign content only. An admin decides on their own
  content from its editor page.
- Catalogue, categories, tags and glossary have no owner. Django's model
  permissions decide, exactly as before. The groups Author and Editor have none
  of them, so they do not see these areas.
- Images: authors and editors see their own uploads and the shared library.
  Deleting is for admins and refused while an image is in use.

## 4. What moved where

| Function | Before | Studio |
|---|---|---|
| Guides with sections and links | Admin form with nested inlines | `studio:content_edit`, one page |
| Prompts, practical examples | Admin forms | `studio:content_edit` |
| Translations | Admin language tabs | language tabs with status |
| My content, review queue | Workspace pages, status only | `studio:content`, `studio:reviews` |
| Reading a submission | Admin draft preview, one language at a time | `studio:review`, read-only, all languages and nested rows |
| Workflow actions | Admin bulk actions and Workspace | buttons on the page, one object at a time |
| Preview | Admin URL | `studio:content_preview` |
| Comparing with the published version | Admin diff | `studio:content_changes` |
| History, restore, recovery | reversion admin | `studio:content_history`, `studio:deleted` |
| Tools, pricing plans, affiliate data | Admin, with a plain change log | `studio:tools`, now with a usable version history |
| Categories, tags, glossary | Admin, with a plain change log | `studio:categories`, `studio:tags`, `studio:glossary`; version history for categories and glossary |
| Images | filer admin, TinyMCE upload view | `studio:media` and the picker in the editor |
| Layout examples | `/editorial/layout-examples/`, HTML to copy | “Insert blueprint” in the text editor; `studio:layout_examples` explains and shows them |

Deliberately not carried over: bulk workflow actions (each decision is bound to
one reviewed version), manual editing of author and publication date, the raw
edit form for revisions, and filer's folder and permission management.

### Version history: recorded and usable

| Content | Versions recorded | History page, comparison, restore | Recovery after deletion |
|---|---|---|---|
| Guides, prompts, practical examples | yes, with everything that belongs to them | yes, as a draft | yes |
| Tools with pricing plans and affiliate data | yes, since the Studio | yes, **effective on the website at once** | no |
| Categories, glossary terms | yes, since the Studio | yes, **effective on the website at once** | no |
| Tags | no | no | no |
| Images | no; older content versions keep pointing at the file | no | no |

Catalogue and glossary have no draft, neither before nor now, so a restored
version is public immediately; the page says so before. Pricing plans and
affiliate data are versions of their tool, not a history of their own. An entry
from before the Studio gets its old state recorded at its first change.

**What a restore does.** The draft becomes exactly the chosen version: texts in
all languages, sections, links, order, relations and tags.
Whatever was added later is removed from the draft, including languages; this is
what the revert in the admin did as well. The current draft is saved in the
history first. Different from the admin: status, approval, author and
publication never come back with a version. The result is a draft and needs a
review, and the public page does not change, not even for a language the draft no
longer has.

Old versions may lack something. What was recorded as empty is restored as
empty. What was never recorded (tags of prompts before the Studio, nested rows
in the oldest versions) is kept as it is and named on the page. Tools,
categories, tags and linked pages that were deleted in the meantime are named
and left out.

### Images

`studio:media` works with the files that are there already: images from filer
and from the former TinyMCE upload (`media/tinymce/`). Every form of their
addresses keeps working and counts as use, in drafts, published versions,
older versions, catalogue and glossary. An image in use cannot be deleted; one
that only older versions show needs a confirmation. TinyMCE files that filer does
not know appear in the library after `adopt_tinymce_images --apply`. The command
adds entries and never touches a file.

**The library is not access control.** It decides who finds an image in the
Studio. The file itself is served to anybody who knows its address, before
publication too. This was the same before the Studio. The names are random; do
not upload anything confidential.

### Planned publication

Guides, prompts and practical examples can carry a publication date ("Publication date" in
the editor, German time). It can be set from the first saved draft on, for the
first publication as well as for the next version of something that is online.

- **The date does not replace the review.** Only a version approved *before* the
  date goes online by itself. If the approval comes later, nothing happens until the
  author publishes or chooses a new date. A change after the approval makes
  it a draft again, as always; the date stays and needs a new approval in time.
- **Until then nothing changes for visitors.** The content stays "approved"; the
  version that is online stays online.
- **Same way as the button.** `core/editorial_schedule.py` calls
  `core.editorial_workflow.perform` in the name of whoever set the date, with every
  check: permission, address, starter guide, examples, reviewed content.
- **A refusal is reported once.** The date is removed and the author finds the
  reason on the overview. An unexpected error is logged and tried again a minute later.
- Publishing by hand and archiving remove the date. Setting and removing it are in
  the version history.

**It needs a job on the server**, running every minute with the environment of the
web application:

```cron
* * * * * cd /path/to/mentoro-ai && /path/to/venv/bin/python manage.py publish_scheduled
```

Running late or twice does no harm: what was missed is published by the next run. Ten
minutes after a date nobody carried out, the editor and the lists say that automatic
publishing did not run.

### Glossary terms

The explanation of a term has the full text editor, the short definition is plain
text. There is no review: a saved change is online, so examples from a blueprint
and new images without a description are refused, as for tools. Explanations from
before the editor open with the paragraphs visitors see, and are stored
unchanged as long as nobody edits them. The topic field offers the topics
in use. A term with the same address in the other language that is not linked is
named below the link field; linking stays a decision. More in
[`GLOSSARY.md`](GLOSSARY.md).

### Blueprints

Seventeen layout blocks (image with text, cards, columns, notices, info boxes,
lists, an opener) are inserted from the toolbar of the text editor. They are
ordinary content afterwards: no marker, no special element, no reference back.

| Part | Where |
|---|---|
| Markup, the only copy | `templates/content/richtext_snippets/<key>.html` |
| Names, categories, order, check for examples and image descriptions | `core/richtext/blueprints.py` |
| Dialog | `studio:blueprint_picker`, `templates/studio/blueprints/` |
| Inserting and editing | “blueprints” in `static/js/studio-editor.js` |

- **Position.** At the cursor; a paragraph is divided there. Inside a heading, a
  list, a table or another block the new one goes behind it. Existing text is
  never replaced, not even a selection. One step for undo.
- **Language.** Example texts come in the language of the content, whatever the
  interface is set to.
- **Examples do not go online.** Texts, images and image descriptions of a
  blueprint are highlighted in the editor and counted below it. A draft can be
  saved with them, but submitting, approving and publishing are refused, for all
  languages and nested rows; “Next step” lists the places. Tools and glossary terms
  have no review, so saving them is refused instead. The check compares texts, so it needs no
  markup and ends as soon as the author has written something else.
- **Images need a description.** Wherever an image comes from: without a
  description a text can be saved, but not submitted, approved or published.
  Clearing the example description is not enough. An image that adds no
  information is marked as decorative in the image dialog; that is stored as
  `role="presentation"` with an empty `alt`, visitors get the empty `alt`. An
  empty `alt` alone counts as missing, because nobody can tell whether it was
  meant. What is online stays online and unchanged; its next version has to
  describe such images or mark them. Tools refuse only images that were not
  already stored without a description.
- **Where there is no button.** Link texts, the short description of a tool and
  the prompt itself: visitors see or copy plain text there.
- **Width.** Cards and columns decide by the space they get whether they stand
  side by side, not by the size of the screen.
- **Older content** with blocks copied from the former examples is unchanged; its
  classes stay in the stylesheet (`@source inline` in `assets/css/base.css`).

To add one: write the template with translated texts, add it to `BLUEPRINTS`,
`make makemessages`, translate, `npm run build`. The tests check the rest.

### AI tools and prompts

"Takes prompts" at a tool decides whether it is suggested for prompts, see
[`INFORMATION_ARCHITECTURE.md`](INFORMATION_ARCHITECTURE.md). The list of tools can be
narrowed to those without a decision. Versions from before the field say nothing about it;
restoring one keeps the current value.

### Import and export of an entry

"Create content" leads to **Import an entry** (`content/import/`), the panel "Versions" of an entry to
its **export**. Both use one JSON format for a guide, prompt or practical example with both
languages, defined in [`studio/entry.schema.json`](../studio/entry.schema.json).

| Part | Where |
|---|---|
| Reading a file strictly: unknown fields, repeated names, types, size (1 MB) | `studio/entry_format.py` |
| Rules, storing, submitting, export | `studio/entry_import.py` |
| Page and JSON answers | `studio/views/entry_import.py` |

It is a second way to fill in the editor's forms, not a second way to store. The same forms validate,
`core.editorial_content` saves and `core.editorial_workflow` submits, so roles, conflict check,
versions and the published page behave as in the editor.

- **All or nothing.** Both languages, sections, links and the submission are one transaction and one
  version. "Check" does the same and takes it back.
- **New:** both languages with title and address. If an entry has one of the addresses or titles,
  nothing is created and that entry is named. A draft the account may not see is mentioned only if its address
  is taken, without its title.
- **Once more:** the identical import reports the entry (`exists`, for a change `unchanged`) and
  writes nothing, also after a lost connection or if two arrive at the same moment.
- **Change:** needs `id` and `token` from an export. If somebody saved since, it is refused.
  What the file does not name stays. A stored section or link has to be listed by its number or named in
  `remove_sections` or `remove_links`.
- **In review or approved:** needs `reopen` or the tick on the page, because the change takes it back.
- **Names** of categories and tools in German or English, or their number. They have to exist. New
  tags are possible and are named by the check.
- **Not possible:** approving, publishing, planning, archiving, deleting, changing status or author,
  uploading images, several entries in one file.

For programs: `POST content/import/?do=check|draft|submit` with `Content-Type: application/json`, the
session of a signed-in account and its CSRF token. There is no key and no other way to sign in. The
answer has `ok`, and either `result`, `id`, `status`, `author`, `token`, `new_tags` or `code`, `reason`,
`problems` (language, section, link, field) and `matches`. `export/?details` adds status, author and planned date.

A new field in an editor form has to be added to the schema; a test compares them.

## 5. Addresses

All routes are in `studio/urls.py`. The former `/editorial/me/content/`,
`/editorial/review/` and `/editorial/layout-examples/` redirect into the Studio.
The former writing endpoints, `/admin/<editorial app>/…` and
`/admin/tinymce/…` no longer exist.

## 6. Database

| Migration | Purpose |
|---|---|
| `core.0001_editorial_notification` | review results for authors |
| `guides.0011`, `prompts.0010`, `usecases.0008`, `compare.0009` | nullable `live_structure` column |
| `guides.0012`, `prompts.0011`, `usecases.0010`, `compare.0010` | `publish_at` and `publish_scheduled_by` for planned publication |
| `core.0002` | notification "not published as planned" |

All migrations only add. No existing row is rewritten. Content published earlier
has no `live_structure` yet; its public page keeps working as before, and the
published structure is captured right before its first edit in the Studio.
Existing reviews produce no notifications in hindsight.

## 7. Rollout

1. Back up the database.
2. Deploy the code, then `python manage.py migrate`. This also refreshes the
   permissions of the groups Author, Editor and Admin. Then
   `python manage.py audit_review_bindings` lists reviews and approvals from before
   the Studio that do not say which content they refer to. It changes nothing (see
   below).
3. `python manage.py compilemessages`, `npm run build`, `collectstatic`, then restart
   the server: it reads the translations once, when it starts. The compiled `.mo`
   files are not in the repository. Without this step new texts appear in English.
   `python manage.py check` warns (`mentoroai.W001`) when they are missing or older
   than the `.po` files.
4. Optional: `python manage.py audit_admin_access` lists authors and editors who
   still have `is_staff`. It changes nothing. `--revoke <id> …` removes the flag
   from exactly the accounts you name.
5. Optional: `python manage.py adopt_tinymce_images` shows which old images the
   library does not know yet; `--apply` adds them.
6. Optional: `python manage.py link_glossary_terms` shows which German and English
   glossary terms from `glossary/translation_pairs.csv` it would link; `--apply`
   links them. Only the English term's `translation_group` changes. `--undo --apply`
   separates every pair of the list again, including pairs linked by hand.
7. Set up the job for planned publication, see [above](#planned-publication).
8. Check with one account per role: open the Studio, write a draft, submit,
   approve, publish.

### Reviews from before the Studio

Guides, practical examples and comparisons used to be approved without a record of what
exactly was approved. No migration invents one:

- **Approved, not published:** cannot be published. The author sees why and
  submits again with one click.
- **In review:** guides, practical examples and comparisons are bound to what the reviewer
  sees when approving. A prompt without a valid binding goes back to the author.
- **Published:** stays online unchanged.

### Going back to a release before the Studio

Not without preparation. The earlier release reads sections, links and tools from
the draft rows, so it would show **unfinished drafts to visitors** and lose
languages that were removed from a draft. With the new release still installed:

```bash
python manage.py prepare_rollback           # what would change
python manage.py prepare_rollback --apply   # then deploy the old release
```

It saves open drafts in the version history and puts the published state back
into the rows. Nobody should edit in between. The added table and columns can
stay. After returning to the Studio the drafts can be restored from the history.
This was tried with `39c4da6` against data edited in the Studio.

### SEO check

`/ops/seo-check/` is a technical page. It now asks for technical admin access (the
same rule as the Django Admin) instead of `is_staff` alone, so authors and editors
with a leftover flag stay out. What it checks and the command for the whole site:
[`SEO_GEO.md`](SEO_GEO.md).

### Before the next production release

Independent of the Studio: `pip-audit` reports known vulnerabilities in packages
the project already uses. Their update was deliberately not part of this change
and should happen first. See the acceptance report and the pull request.

## 8. Tests

| File | Covers |
|---|---|
| `studio/tests/test_access.py` | every role against every kind of page, direct addresses, former admin addresses, privacy of the pages |
| `studio/tests/test_editing.py` | saving, languages, nested rows, manipulated input, conflicts, lists |
| `studio/tests/test_entry_import.py` | import and export: every kind, repeated and simultaneous imports, conflicts, roles, broken files, the page without scripts |
| `studio/tests/test_workflow.py` | all actions for all types, review page, notifications, concurrency |
| `studio/tests/test_planned_publication.py` | dates: setting, review, going online, refusals, errors, a job that does not run |
| `studio/tests/test_revisions.py` | history, restore, recovery, language versions |
| `studio/tests/test_reference.py` | tools, plans, affiliate data, categories, tags, glossary with formatted explanations |
| `studio/tests/test_media.py` | upload checks, visibility, deletion |
| `studio/tests/test_draft_isolation.py` | every public page stays identical, byte for byte, while drafts change; related content, starter guide, addresses, rollback |
| `studio/tests/test_blueprints.py` | the library, sanitizer, stylesheet, languages, which fields offer it, examples and image descriptions in the workflow, same block in preview, review and public page |
| `studio/tests/test_long_texts.py` | the markup that folding and the reference view need |
| `studio/tests/test_contracts.py` | promises across the Studio: reading writes nothing, never published content is nowhere, locks, text editor settings, German texts |
| `core/tests/test_publish_marker.py` | publishing is one unit and leaves nothing behind when it fails |
| `studio/tests/test_audit_admin_access.py` | staff status audit |

What became of every test of the removed admin: [`STUDIO_TEST_PARITY.md`](STUDIO_TEST_PARITY.md).
Browser tests and screenshots, one command each: [`e2e/README.md`](../e2e/README.md).

## 9. Known limits

- Tags have no history of their own; a deleted tool, category, term or tag cannot
  be recovered in the interface.
- Files other than images can no longer be managed in the interface.
- Uploaded files are public for anybody who knows the address.
- A starter guide is replaced in two steps: publish the current one without the
  setting, then publish the new one with it.
- The first save of a text from another source can change its notation (`ä` or
  `&auml;`); the comparison then says that only the formatting differs.
- Links in the content check addresses when saving, not continuously.
