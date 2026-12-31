# Interface and user experience

What exists, who uses it, what was wrong and what must not get lost. Written for
the revision of December 2026; keep the overviews current when pages change.
Design rules are in [`../DESIGN.md`](../DESIGN.md), users and purpose in
[`../PRODUCT.md`](../PRODUCT.md), the Studio's inner workings in
[`STUDIO.md`](STUDIO.md).

## 1. Pages and components

| Area | Pages | Templates |
|---|---|---|
| Frame | header with language and account menu, mobile menu, footer, messages, preview banner | `base.html`, `partials/_nav_links.html`, `partials/_language_menu.html`, `partials/_user_menu.html` |
| Entrance | home, "What can I find on MentoroAI?" | `content/` |
| Topic page | the history of AI: timeline, eight chapters, diagrams, sources ([AI_HISTORY.md](AI_HISTORY.md)) | `content/ai_history/` |
| Lists | guides, prompts, tools (search, free tier, categories), practical examples, glossary (search, letters, topics), search results | `*/…_list.html`, `search/results.html` |
| Prompt Studio | create, improve, templates | `prompt_studio/`, `prompts/`, `partials/_prompt_studio_nav.html`, `static/js/prompt-studio/` |
| Details | guide with sections, prompt, tool, practical example, glossary term | `*/…_detail.html` |
| Account | sign in, sign up (open and closed), overview, e-mail, passwords, connections, confirmations | `account/`, `socialaccount/` |
| Newsletter | subscribe, confirm, unsubscribe, results | `newsletter/` |
| Legal | legal notice, privacy, cookies, terms, copyright | `legal/` |
| Errors | 400, 403, 404, 500; 410 for the former comparisons | `templates/*.html` |
| Studio work | overview per role, content lists, choose type, editor for three types, preview, translations, version history, changes, deleted content | `studio/dashboard.html`, `studio/content/` |
| Studio review | queue, submitted content with decision | `studio/reviews/` |
| Studio library | images, image picker, 17 blueprints | `studio/media/`, `studio/blueprints/` |
| Studio reference data | tools with plans and affiliate data, categories, tags, glossary | `studio/reference/` |
| Studio help | help and style guide, all blueprints | `studio/help.html`, `studio/layout_examples.html` |

Shared parts: `_page_head`, `_kind_icon`, `_editorial_card`, `_tool_card`,
`_side_list` (pages beside a text), `_side_tools` (tools beside a text), `_detail_meta`, `_outline`, `pagination`, `breadcrumbs`, `copy_block`,
`author_info_card`.

## 2. Journeys

1. A newcomer opens the home page, sees the six areas, starts with the starter guide.
2. Somebody searches a word, finds a guide or tool, or continues in the glossary.
3. Somebody narrows the tools to a category or to free ones and opens one.
4. Somebody copies a prompt, or an example inside a guide.
5. A reader changes language and colours and stays on the same page.
6. A new author creates a first text, fills in German, then English, submits it.
7. An author builds a long guide from sections, images and blueprints.
8. An editor asks for changes, reads the second attempt, approves it.
9. The author publishes; the next draft stays invisible.
10. An earlier version is read, compared and restored.
11. An administrator changes a tool, a category, a tag, a term.

All of them are played by the browser tests in [`../e2e`](../e2e/README.md).

## 3. Findings and what became of them

Relevance: **A** blocks or misleads, **B** costs time or trust, **C** polish.

| # | Finding | For whom | | Result |
|---|---|---|---|---|
| 1 | Pages wider than the screen at 320 px, privacy also at 390 px | phones, zoom | A | fixed, tested at six widths |
| 2 | A message laid an invisible layer over the page that swallowed clicks | everybody signed in | A | fixed, tested |
| 3 | Text too pale in many places (340 places in the automated check) | everybody | A | fixed in the tokens |
| 4 | Language and list selects, name fields without a usable label | screen readers | A | fixed |
| 5 | The home page did not say what the site offers; search only as an icon | newcomers | A | areas first, search in the hero, two entrances |
| 6 | Two rows of header on phones, sign in not in the menu | phones | B | one row, sign in inside |
| 7 | No orientation in long guides | readers | A | outline beside or above the text |
| 8 | Lines of 85 and more characters | readers | B | about 70 |
| 9 | Cards with coloured gradients and headers, large and hard to compare | readers | B | one quiet card; tools 15 % shorter on phones |
| 10 | Comparison columns did not line up | readers | B | strengths and limits on one line |
| 11 | Long prompts inside guides cut off, no way to copy them | readers | B | wrapped, copy button |
| 12 | Nothing found, and no way on | newcomers | B | leads to the glossary with the same word |
| 13 | "Create an account" led to "closed" | newcomers | B | says so before the click |
| 14 | "du" and "Sie" mixed | German readers | B | "du" throughout, legal pages and cookie dialog unchanged |
| 15 | A long guide was one endless form | authors | A | sections fold from four on, errors open them |
| 16 | The original stood above the translation, out of sight while writing | translators | A | beside the text, stays open |
| 17 | The page jumped while editors started (shift up to 0.23) | authors | B | at most 0.04 |
| 18 | HTML paths, struck-through language codes | authors | B | word count only, "EN missing" |
| 19 | Administrators saw "nothing here" although content existed | administrators | B | button to everybody's content |
| 20 | Tags needed a web address, categories did not | administrators | C | derived from the name |
| 21 | Fonts of 370 to 590 KB for a first visit | mobile connections | B | 240 KB, complete files because of their licences; text shows before they arrive |
| 22 | Account, newsletter and sign-in pages had the browser title "MentoroAI" | tabs, screen readers | C | each has its own |
| 23 | The search knew whole words only ("chat" missed ChatGPT) and not the sections of guides | readers | A | parts of names, typing errors, questions, all published text, glossary |
| 24 | Pages wider than the screen at 320 px with text twice as large | low vision | A | fixed, tested on website and Studio |
| 25 | An outline could lead to another element with the same id | readers | B | anchors avoid every id of the page |
| 26 | Copied code lost blank lines and spaces | readers | A | copied unchanged |
| 27 | The glossary showed two lists while searching, with different rules | readers | A | one search and one list ([`GLOSSARY.md`](GLOSSARY.md)) |

Findings of the quality check of December 2026, before the present design went into the website:

| # | Finding | For whom | | Result |
|---|---|---|---|---|
| 28 | The cookie dialog had no name, did not take the focus and let it leave | keyboard, screen readers | A | fixed, tested; consent itself works as before |
| 29 | Signing in from a page led to the account instead of back | readers | B | leads back; only to addresses of this website |
| 30 | Two people who saved the same title at the same moment got an error page | authors | A | the second one gets the next free address |
| 31 | A click on the bar of a block in the editor could miss while the editor drew it anew | authors | A | the press counts, also by touch and keyboard |
| 32 | First and last name in the account did not offer the browser's own data | everybody | B | `autocomplete` |
| 33 | Buttons and small texts of the cookie dialog had 3.5 to 4.48 instead of 4.5 to 1; a switch that is off was hardly visible, its focus and the high contrast mode not at all | low vision, keyboard | A | fixed with the tokens of the design, every state is measured in `e2e/readers.js` |
| 34 | The cookie dialog named the privacy policy without a link; on the policy itself it covered the text | everybody | A | link in both languages; there the dialog stands below the text, which stays readable and reachable before the choice |

Suggestions that change what the product does, and were therefore left alone:
search and filters on the lists of guides, prompts and practical examples; a level (beginner, advanced) for guides; an explanation of the tool
ratings; public pricing plans; drawn icons instead of emoji in the blueprints; a
shorter "What can I find" page.

### How the search answers

All words have to match; the beginning of a word is enough. If nothing matches, a
corrected spelling is tried, then any of the words, and the page says which. Words
in quotes and exclusions (`-word`) are taken literally. A title made up mostly of
the search words comes first, then titles that contain them, then text by
relevance. Terms of the glossary stand in a block of their own. Everything is read
from the published snapshots (`search/adapters/published.py`); corrections come
from public titles, tool names and terms only (`search/spelling.py`).

Type and topic narrow the finished answer (`search/facets.py`), so no filter works on a list that
was cut before. Every number says how many results a choice will show. A topic without
results, from an old link for example, is ignored and the page says so.

## 4. Functions that have to survive every redesign

| Function | Guarded by |
|---|---|
| Lists only show what is published in the current language | `*/tests/test_*language*`, `core/tests/test_inventory_matches_public_lists.py` |
| Drafts never reach visitors: page, lists, home, search, previews | `studio/tests/test_draft_isolation.py`, `e2e/flows.js` |
| Filters keep each other, pagination keeps the filters | `catalog/tests/test_filters_and_pagination.py`, `e2e/readers.js` |
| Language switch leads to the same content or its list | `core/tests/test_views_i18n_set_language.py`, `e2e/readers.js` |
| Title, description, canonical, hreflang, structured data | `*/tests/test_seo*`, `core/tests/test_seo_alternates.py` |
| Rich text is sanitized once and nowhere bypassed | `core/tests/test_richtext_contract.py`, `core/tests/test_outline.py` |
| The search finds published text only, in one language | `search/tests/` |
| Glossary: search, letters and topics keep each other; older explanations stay unchanged | `glossary/tests/`, `studio/tests/test_reference.py`, `e2e/glossary.js` |
| Reading view: air changes, type size, width and content do not; no effect outside `[data-reading-view]` | `content/tests/test_reading_view.py`, `e2e/reading.js` |
| Glossary links in texts show the definition in the page's language, without JavaScript they stay links | `glossary/tests/test_explained_terms.py`, `e2e/reading.js` |
| Without a connection public pages show help; private areas are not touched, nothing personal is kept | `content/tests/test_offline.py`, `e2e/offline.js` |
| Consent before statistics; previews load neither; the cookie dialog is legible and leads to the policy | `content/tests/test_klaro_config.py`, `e2e/readers.js` |
| Roles, ownership, address guessing | `studio/tests/test_access.py`, `core/tests/test_idor_probes.py` |
| Review, approval, publication, withdrawal | `studio/tests/test_workflow.py`, `e2e/flows.js` |
| Conflicts are reported, nothing is overwritten | `studio/tests/test_editing.py`, `e2e/flows.js` |
| Version history and restore | `studio/tests/test_revisions.py`, `e2e/flows.js` |
| Links to other websites open in a new tab | `core/tests/test_external_links.py` |
| Design values have one source, and every pair of colours keeps its contrast | `core/tests/test_design_tokens.py` |
| 17 blueprints with their rules | `studio/tests/test_blueprints.py`, `e2e/blueprints.js` |
| Folding, reference view, stable layout | `studio/tests/test_long_texts.py`, `e2e/editing.js` |
| Reference data in the Studio only | `studio/tests/test_reference.py`, `studio/tests/test_audit_admin_access.py` |
