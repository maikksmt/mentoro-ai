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
| The same, after an explicit choice and with a password | memory | `localStorage`, encrypted | no |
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
`manage.py comparison_archive` counts and exports what exists there; [RELEASE_PROMPT_STUDIO.md](RELEASE_PROMPT_STUDIO.md)
says how, also with the release that does not have it yet.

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

The column "Proof" names the test or document. The issues hold the full wording.

### #227

| | Criterion | Proof |
|---|---|---|
| A1 | One menu item, three areas, shared sub-navigation | `e2e/prompt-studio.js`: one entry in the menu; `content/tests/test_footer.py`: one entry in footer, home page, topic overview and search; `prompts/tests/test_tool_assignment.py`: area navigation on every page |
| A2 | Create, improve, templates; basic and advanced; profiles; targets; blocks; variables; live output | `prompt_studio/tests/js/model`, `compose`, `rules`; `e2e/prompt-studio.js`: newcomer, developer, fields follow the area of use, tool and model |
| A3 | Start structure per profile, content gaps documented, sources for hints, neutral and free-text target | `static/js/prompt-studio/profiles.js`, `targets.js` (source, version and date per hint, checked by `prompt_studio/tests/js/rules`); gaps in [PROMPT_STUDIO.md](PROMPT_STUDIO.md) |
| A4 | Rule check, suggestions, original, versions, undo | `prompt_studio/tests/js/rules`, `improve`; `e2e/prompt-studio.js`: suggestion applied and taken back, revision beside the original |
| A5 | Test notes, reusable templates, import, export, copy, order for an external AI | `prompt_studio/tests/js/transfer`, `improve`; `e2e/prompt-studio.js`: template with variables, test note, order for another AI |
| A6 | No private data leaves the browser; storage only on request; full deletion; error cases | `e2e/prompt-studio.js`: nothing leaves the browser, stored projects, damaged files, no clipboard and no storage; `prompt_studio/tests/test_workspace.py`: content security policy, no tag manager |
| A7 | Library complete, language-safe and publication-safe; addresses unchanged | `prompt_studio/tests/test_workspace.py`: published text only, drafts stay private; unchanged tests of `prompts/` |
| A8 | Comparisons retired everywhere, 410, data kept | `compare/tests/test_retirement.py`; [COMPARISONS_RETIREMENT.md](COMPARISONS_RETIREMENT.md) |
| A9 | German and English, separate prompt language, responsive, accessible | `core/tests/test_translations.py`, `test_german_address.py`; `e2e/prompt-studio.js`: keyboard, names and references, phone, every width with 200 % text |
| A10 | Unit, Django and browser tests | 83 JavaScript tests, 3,142 Django tests, browser flows in Chromium, Firefox and WebKit |
| A11 | Full CI, documented test changes, performance, screenshots | CI of the pull request; test changes in [COMPARISONS_RETIREMENT.md](COMPARISONS_RETIREMENT.md); measurements below |
| A12 | Pull request to `dev`, no merge, no deployment | Pull request to `dev` |

### #24 and #23

| | Criterion | Proof |
|---|---|---|
| B1 | List without filter unchanged | unchanged tests in `prompts/tests/test_views_public.py` |
| B2 | Filter returns exactly the published assignments in the language, once each | `prompts/tests/test_tool_assignment.py`: each once, language versions kept apart |
| B3 | No drafts, archived or hidden tools in options or results | same file: public tools with a public prompt; unknown or hidden tool |
| B4 | Pagination, reset, no hits, invalid slug | same file: paging keeps the filter, empty result with a way back, no indexable address |
| C1 | Up to six published prompts on the tool page, stable order | same file: up to six and the way to the rest |
| C2 | Draft changes invisible until published | same file: a draft is neither added nor removed |
| C3 | Hidden without prompts; link to the filtered list with more than six | same file: nothing suitable means no section; up to six and the way to the rest |
| C4 | Similar tools and tool facts unchanged | unchanged tests in `catalog/tests/` |

### #127

| | Criterion | Proof |
|---|---|---|
| D1 | Complete German and English text | drafts handed to the project owner, not part of the repository |
| D2 | Three or more original before/after examples and a reusable template | three before/after examples and a template in both drafts |
| D3 | Step-by-step process with criteria, limits, privacy | in both drafts |
| D4 | Sources and links checked | checked on 27 December 2026 |
| D5 | Studio preview, editorial review, release | by the editors |

Not covered: the examples of the guide were not run with real assistants, and
nothing was tested on physical phones or with a real screen reader.

## Measurements

Local server, Chromium, 390 px wide, uncompressed sizes, 27 December 2026.

| Page | Requests | Size | JavaScript | Layout shift | Database queries |
|---|---|---|---|---|---|
| `/de/prompt-studio/` | 40 | 951 KB | 497 KB | 0 | 2 |
| `/de/prompts/` | 16 | 772 KB | 290 KB | 0 | 5, with filter 6 |
| `/de/guides/` for comparison | 15 | 725 KB | 290 KB | 0 | |

The modules of the workspace are 212 KB, 58 KB with gzip. With 1,500 lines of
context, updating the prompt takes less than 20 ms after a typing pause.
The query counts leave out the cache table and do not grow with the content.
