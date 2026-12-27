# Prompt Studio: baseline, plan and acceptance matrix

Written before the implementation of issues #227, #24, #23 and #127.
How the finished feature works is described in [PROMPT_STUDIO.md](PROMPT_STUDIO.md).

## Baseline

| | |
|---|---|
| Base | `dev` at `f5eddfc7f861a031bef56d9ccc0a4fa7e3a2c96f` (merge of #231) |
| Branch | `feature/prompt-studio` |
| Release PR #232 (`dev` to `main`) | open, not touched by this work |
| Python / Django | 3.12 / 5.2.20 |
| Tailwind CSS / DaisyUI | 4.1.17 / 5.5.8 |
| HTMX / TinyMCE | 2.0.8 / 8.12.0 |
| Database | PostgreSQL (CI: 15, checked locally with 16) |
| Django test suite | 3,485 tests, all passing |
| System check / missing migrations | none / none |
| Browser CI | Playwright 1.63.0: Chromium, Firefox, WebKit |

## Architecture

**A new Django app without models.** `prompt_studio` owns one public page,
`/<lang>/prompt-studio/`. Private work never reaches it: the server delivers
the page, the public tool names and - with `?template=<slug>` - one published
prompt. Everything else happens in ES modules below
`static/js/prompt-studio/`, tested with Node's own test runner. No framework,
no new dependency, no build step for JavaScript.

**The library stays where it is.** `/<lang>/prompts/` and the detail pages keep
their addresses, views and data. They get the shared sub-navigation, the tool
filter and the action that opens a private copy.

**One rule for "which prompts belong to this tool".** #24 and #23 use the same
function, built on `visible_in_language()`, `Tool.objects.public()` and the
published membership in `live_structure`.

### Data flows

| Data | From | To | Leaves the browser? |
|---|---|---|---|
| Published prompt, tool names | database, public querysets only | page | public already |
| Private prompt, variables, versions, test notes | input fields | memory of the page | no |
| The same, after an explicit choice | memory | `localStorage` | no |
| Export | memory | file on the device | no |
| Import | file on the device | validated, then memory | no |
| Copy | memory | clipboard | only where the visitor pastes it |

### Modules affected

`mentoroai/urls.py`, `prompts/`, `catalog/views.py`, `core/` (services,
context processors, sitemaps, SEO, i18n), `search/`, `studio/`, `compare/`,
`guides/presentation.py`, public templates, `assets/css/input.css`, `e2e/`,
CI workflows, both message catalogues, `docs/`.

## Order of work

1. JavaScript core with unit tests: data model, profiles, targets, composition,
   variables, rules, versions, transfer, storage.
2. Page, design and interface for creating and improving.
3. Library: sub-navigation, private copy, tool filter, prompts on tool pages.
4. Comparisons retired, navigation switched in the same step.
5. Platform texts, roadmap, SEO, translations, privacy policy.
6. Guide drafts for #127.
7. Browser tests, full checks, review, pull request to `dev`.

## Inventory of the content type "comparisons"

| Area | Where | Plan |
|---|---|---|
| Data | `compare.Comparison`, translations, `ComparisonToolEntry`, `live_i18n`, `live_entries` | keep |
| Migrations, version history, review binding | `compare/migrations`, `core/*editorial*`, reversion | keep |
| Public pages | `/<lang>/compare/`, `/<lang>/compare/<slug>/` | HTTP 410 |
| Navigation, footer, home, topic overview, roadmap | `templates/` | remove |
| Teasers, related content, counters | `core/services.py` | remove, new cache version |
| Search | `search/` registry, adapter, filters | remove |
| Sitemap, SEO texts | `core/sitemaps.py`, `core/seo/`, `robots.txt` | remove |
| Studio: list, form, preview, review, counters | `studio/content_types.py`, `studio/forms/content.py` | remove |
| Creating and publishing in code | `core/editorial_content.py`, `core/editorial_workflow.py` | refuse |
| Deleting a tool used in a comparison | `catalog/deletion.py` | keep: protects the archive |
| Guide items that point to a comparison | `guides/presentation.py` | not shown; data kept |
| Images used in a comparison | `studio/image_usage.py` | still count as used |

The production database is not reachable from the development environment.
`manage.py comparison_archive` counts and exports what exists there.

## Risks

| Risk | Answer |
|---|---|
| Google Tag Manager runs on every public page and could be configured to read form fields | not loaded on the workspace page; content security policy forbids connections |
| The JavaScript catalogue ignores the language of the page | language-prefixed catalogue address |
| A language switch reloads the page and loses unsaved work | warning before leaving, opt-in storage |
| Imported files are untrusted | size limit, strict schema, text nodes only |
| Provider hints age | few profiles on family level, source and date in code, a test for completeness |
| Old search entries and cached teasers for comparisons | 410 and a new cache version |

## Acceptance matrix

The column "Proof" names the test or document. It is filled in with the
implementation; an empty cell means not yet met.

### #227

| | Criterion | Proof |
|---|---|---|
| A1 | One menu item, three areas, shared sub-navigation | |
| A2 | Create, improve, templates; basic and advanced; profiles; targets; blocks; variables; live output | |
| A3 | Start structure per profile, content gaps documented, sources for hints, neutral and free-text target | |
| A4 | Rule check, suggestions, original, versions, undo | |
| A5 | Test notes, reusable templates, import, export, copy, order for an external AI | |
| A6 | No private data leaves the browser; storage only on request; full deletion; error cases | |
| A7 | Library complete, language-safe and publication-safe; addresses unchanged | |
| A8 | Comparisons retired everywhere, 410, data kept | |
| A9 | German and English, separate prompt language, responsive, accessible | |
| A10 | Unit, Django and browser tests | |
| A11 | Full CI, documented test changes, performance, screenshots | |
| A12 | Pull request to `dev`, no merge, no deployment | |

### #24 and #23

| | Criterion | Proof |
|---|---|---|
| B1 | List without filter unchanged | |
| B2 | Filter returns exactly the published assignments in the language, once each | |
| B3 | No drafts, archived or hidden tools in options or results | |
| B4 | Pagination, reset, no hits, invalid slug | |
| C1 | Up to six published prompts on the tool page, stable order | |
| C2 | Draft changes invisible until published | |
| C3 | Hidden without prompts; link to the filtered list with more than six | |
| C4 | Similar tools and tool facts unchanged | |

### #127

| | Criterion | Proof |
|---|---|---|
| D1 | Complete German and English text | |
| D2 | Three or more original before/after examples and a reusable template | |
| D3 | Step-by-step process with criteria, limits, privacy | |
| D4 | Sources and links checked | |
| D5 | Studio preview, editorial review, release | by the editors |
