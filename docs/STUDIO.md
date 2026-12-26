# MentoroAI Studio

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
| Notifications | `core/editorial_notifications.py`, `core/models` | review results for the author |
| Lists and numbers | `studio/queries.py` | one queryset each for lists, dashboard, queue and badges |
| Forms and views | `studio/forms`, `studio/views` | input, messages, redirects |
| Display | `templates/studio`, `static/js/studio*.js`, `.studio-*` in `assets/css/input.css` | interface |

Decisions worth knowing before you change something:

- **Server-rendered, small scripts.** Templates, DaisyUI and Heroicons as in the
  rest of the project. Three scripts add theme and menu, form comfort and the
  rich text editor. No new dependency.
- **Explicit saving, no autosave.** A save creates a version and can reopen a
  review, so it must be a decision. `Ctrl/Cmd+S` saves, leaving with unsaved
  changes warns.
- **Pages know what they were based on.** Every form carries a token. If the
  content changed in the meantime, nothing is overwritten; the person sees the
  conflict and keeps their input.
- **Editing never changes the public page.** A change to approved or published
  content becomes a draft. Visitors keep the published version until the next
  publication, including sections, links, tools and comparison entries.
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
| Prompts, use cases, comparisons | Admin forms | `studio:content_edit` |
| Translations | Admin language tabs | language tabs with status |
| My content, review queue | Workspace pages, status only | `studio:content`, `studio:reviews` |
| Reading a submission | Admin draft preview, one language at a time | `studio:review`, read-only, all languages and nested rows |
| Workflow actions | Admin bulk actions and Workspace | buttons on the page, one object at a time |
| Preview | Admin URL | `studio:content_preview` |
| Comparing with the published version | Admin diff | `studio:content_changes` |
| History, restore, recovery | reversion admin | `studio:content_history`, `studio:deleted` |
| Tools, pricing plans, affiliate data | Admin | `studio:tools` |
| Categories, tags, glossary | Admin | `studio:categories`, `studio:tags`, `studio:glossary` |
| Images | filer admin, TinyMCE upload view | `studio:media` and the picker in the editor |
| Layout examples | `/editorial/layout-examples/` | `studio:layout_examples` |

Deliberately not carried over: bulk workflow actions (each decision is bound to
one reviewed version), manual editing of author and publication date, the raw
edit form for revisions, and filer's folder and permission management.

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

All migrations only add. No existing row is rewritten. Content published earlier
has no `live_structure` yet; its public page keeps working as before, and the
published structure is captured right before its first edit in the Studio.
Existing reviews produce no notifications in hindsight.

Version history also covers catalogue and glossary now, because the admin's own
change log no longer records them.

## 7. Rollout

1. Back up the database.
2. Deploy the code, then `python manage.py migrate`. This also refreshes the
   permissions of the groups Author, Editor and Admin.
3. `python manage.py compilemessages`, `npm run build`, `collectstatic`.
4. Optional: `python manage.py audit_admin_access` lists authors and editors who
   still have `is_staff`. It changes nothing. `--revoke <id> …` removes the flag
   from exactly the accounts you name.
5. Check with one account per role: open the Studio, write a draft, submit,
   approve, publish.

Going back: deploy the previous version. The added table and columns do not
disturb it and can stay. Content edited in the Studio meanwhile is ordinary
content.

`/ops/seo-check/` is unchanged and still asks for `is_staff`.

## 8. Tests

| File | Covers |
|---|---|
| `studio/tests/test_access.py` | every role against every kind of page, direct addresses, former admin addresses, privacy of the pages |
| `studio/tests/test_editing.py` | saving, languages, nested rows, manipulated input, conflicts, lists |
| `studio/tests/test_workflow.py` | all actions for all types, review page, notifications, concurrency |
| `studio/tests/test_revisions.py` | history, restore, recovery, language versions |
| `studio/tests/test_reference.py` | tools, plans, affiliate data, categories, tags, glossary |
| `studio/tests/test_media.py` | upload checks, visibility, deletion |
| `studio/tests/test_audit_admin_access.py` | staff status audit |

## 9. Known limits

- Tags of a prompt are not part of its version history.
- Files other than images can no longer be managed in the interface.
- Restoring a version never removes a language that was added later.
- Links in the content check addresses when saving, not continuously.
