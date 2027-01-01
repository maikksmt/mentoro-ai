# 🧾 Changelog

All notable changes to **MentoroAI** will be documented in this file.   
This project follows the [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) format  
and adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased]

### Added

- one source for all values of the design, `assets/css/tokens.json`, and a generator for the
  stylesheet (`docs/DESIGN_TOKENS.md`); tests calculate the contrast of every pair of colours
- preview pictures for shared links in German and English, and a logo for structured data
- a licence for each kind of file: the logo, the area icons and the preview pictures are not under the
  GPL, own illustrations are CC BY 4.0 (`docs/BRAND_ASSETS_LICENSE.md`). The rights in the software stay as
  they were. Notices of bundled software and icons are in `docs/THIRD_PARTY_NOTICES.md`
- Studio: "Import an entry" takes over a prepared guide, prompt or practical example with both
  languages in one step, as a draft or submitted for review. Everything is stored or nothing,
  the same import again creates no second entry, and a change needs the state it is based on. Every
  entry can be exported in the same format (`docs/STUDIO.md`, `studio/entry.schema.json`). The skill
  `mentoro-studio` uses it instead of filling in the forms (#275)
- AI tools say whether they take prompts: yes, only in some functions, or no. A tool that
  takes none is no longer suggested for prompts, neither on its page nor with templates or in the
  Prompt Studio, and cannot be assigned to a template. `classify_tool_prompts` makes the first
  classification from a reviewed list; without `--apply` it only reports (#274)
- Prompt Studio: signed-in users can store projects in their account, if they allow it.
  Signing in is enough; an extra password is possible, and then the server cannot read
  them. Off until the server has a key (`DJANGO_PROMPT_STORAGE_KEYS`,
  `docs/PROMPT_STUDIO.md`). Privacy and cookie policy describe it
- `reencrypt_prompt_projects`, a command that checks whether the configured keys open every
  project in accounts and, with `--apply`, encrypts them with the newest key
- four skills for Claude Code that research, write, review and submit content
  (`docs/EDITORIAL_SKILLS.md`), with evaluation cases, a local test Studio and
  checks for every pull request. Every text is compared with its sources before it may be submitted
- search results can be narrowed to a category of tools, guides and practical examples or
  to a tag of prompt templates, together with the type; explained terms lead to their topic
  in the glossary (#255)
- a help page in German and English instead of the browser's error when a public page is
  opened without a connection. A small service worker keeps these two pages and nothing else
  (`docs/OFFLINE.md`, #260)
- images uploaded for texts are delivered in a suitable size: two smaller WebP copies made at the
  upload, `srcset`, reserved space and lazy loading below the first image. Older
  uploads get theirs with `manage.py build_image_variants --apply` (#259)
- public pages no longer load a catalogue of script texts that nothing on them used (#259)
- glossary terms explained in the text: pressing a link to the glossary shows the current short
  definition beside it, with a way to the full entry. Nothing is requested for it, and
  without JavaScript the links work as before (#256)
- reading view: guides, practical examples, prompt templates, glossary terms and the history
  of AI can be read compact or spacious. The choice stays in the browser (`localStorage`,
  key `mentoroai-reading`); "Standard" looks as before and removes it (#258)
- RSS and Atom feeds in German and English for new and updated guides, practical examples
  and prompt templates: `/de/feed/rss.xml`, `/de/feed/atom.xml`, the same below `/en/` (#257)
- "My account" shows whether author access has been granted and how to ask for it; the
  account menu, the home page and the closed Studio tell registered people without it, too. The button
  for registering no longer sounds as if it made people authors
- planned publication: guides, prompts and practical examples get a date in the Studio and go
  online by themselves once approved; needs `publish_scheduled` to run every minute on
  the server (`docs/STUDIO.md`)
- topics above the lists of practical examples and guides: both use the categories of
  the AI tools, and category pages in the catalogue lead to the examples too. An
  assignment becomes public with the release, like every other change
- rules for writing practical examples (`docs/PRACTICAL_EXAMPLES.md`)
- guides, use cases and prompt templates lead to the pages of the other types that
  link to them or are linked in them ("Goes well with this"); guides also name their
  AI tools, catalogue categories their guides, and glossary terms the pages that link
  to them (`docs/INFORMATION_ARCHITECTURE.md`)
- `content_structure_report`, a read-only command that counts how categories, tags,
  topics and links are used, and `trim_tool_categories`, a reviewed clean-up of tool
  categories that writes nothing without `--apply`
- "About MentoroAI" at `/de/about/` and `/en/about/`: how texts are made and what AI
  does, how tools are selected, independence and where to report mistakes
- rules for search engines and AI search, a table of crawlers and a catalogue of
  questions for checking visibility (`docs/SEO_GEO.md`)
- `seo_check`, a command that checks every address of the sitemaps, and the same
  checks on `/ops/seo-check/`: canonical, hreflang both ways, duplicates, sitemap,
  structured data and links
- `submit_indexnow`, a command that reports changed public pages to Bing and
  others; it needs `INDEXNOW_KEY` and sends nothing without `--apply`
- tool pages lead to the published guides and use cases that work with the tool
- catalog categories with at least three tools have a title, a description and a
  place in search engines; structured data names publisher, breadcrumbs, dates
- glossary: filter by topic, related terms, links to guides and other pages that are
  about a term, and the full text editor for explanations in the Studio
  (`docs/GLOSSARY.md`)
- one design for all e-mails to users, in German and English, as HTML and plain text,
  light and dark; `preview_emails` writes them to files without sending anything
  (`docs/EMAIL_SYSTEM.md`)
- "The History of Artificial Intelligence" at `/de/ai-history/` and
  `/en/ai-history/` (#128): eight chapters from the 1930s to the end of 2026,
  a timeline that can be filtered, profiles, historical pictures, ten
  diagrams with a version in words, and a list of sources. The page works
  without JavaScript and is kept in the code, not in the Studio
  (`docs/AI_HISTORY.md`)
- Prompt Studio at `/de/prompt-studio/` and `/en/prompt-studio/`: write, check
  and improve own prompts, free and without an account. Eleven areas of use, a
  basic and an advanced editor, variables, text blocks, targets with hints from
  the providers' documentation, versions with test notes, comparison with the
  original, project files and optional storage on the device, encrypted with a password
  the visitor chooses. Nothing a visitor writes is sent anywhere (`docs/PROMPT_STUDIO.md`)
- "Adapt in the Prompt Studio" on every prompt opens a private copy
- the prompt list can be filtered by recommended AI tool (#24), and tool pages
  show up to six suitable prompts (#23)
- `comparison_archive`, a command that counts, exports and compares the stored
  comparisons, and `scripts/release_check.sh`, which uses it before and after the
  release and stops at the first error (`docs/RELEASE_PROMPT_STUDIO.md`)
- unit tests for JavaScript (`npm test`) and browser tests of the Prompt Studio
- MentoroAI Studio at `/de/studio/` and `/en/studio/`: one place for writing,
  translating, reviewing, publishing and version history of guides, prompts, use
  cases and comparisons, and for tools, pricing, affiliate data, categories,
  tags, glossary and images – in German and English, light and dark, on desktop,
  tablet and phone
- a read-only review page showing editors exactly what was submitted, in all
  languages and including sections, links and comparison entries
- a counter for open reviews and a notice for authors when their content was
  approved or needs changes
- conflict detection: a page opened earlier no longer overwrites a newer version
- version history with comparison and restore for tools (with pricing and
  affiliate data), categories and glossary terms
- `audit_admin_access`, a command listing editorial accounts that still have
  staff status
- `audit_review_bindings`, `adopt_tinymce_images` and `prepare_rollback`,
  commands for the rollout; without `--apply` they only report
- `link_glossary_terms`, a command that links 131 pairs of German and English
  glossary terms; without `--apply` it only reports, `--undo` separates them again
- blueprints: 17 layout blocks that are inserted from the text editor with a
  visual library and edited like text; example texts and images are highlighted
  and cannot be submitted for review or published
- images in texts need a description, or the mark as decorative, before a text
  can be submitted for review or published; published pages stay as they are
- browser tests of the editorial cycle (`e2e/run.sh`)
- an outline for long guides and use cases, built while the page renders; a copy
  button for examples in texts; a search on the home page
- in the Studio, sections and compared tools fold from four on, and the original
  stays beside the translation on wide screens
- the search finds parts of names ("chat" finds ChatGPT), other spellings, typing
  errors and questions; it reads guide sections, comparison entries, linked tools,
  categories, tags and personas, explains glossary terms and narrows by type
- licence texts and sources of all fonts, and a script that builds the reduced
  files (`static/fonts/README.md`)
- `DESIGN.md`, `PRODUCT.md` and `docs/UI_UX.md`: design system, product context,
  overview of pages, journeys and findings
- browser tests for readers, long texts and reference data, run with Chromium,
  Firefox and WebKit on every pull request

### Changed

- new design for the website, the account, the Studio and the e-mails, with a new logo: every
  area has its colour and its tab, lists are open instead of cards, headings in Lexend and texts in
  Source Sans 3. Addresses, texts, functions and stored content stay as they were (`DESIGN.md`;
  release and way back: `docs/RELEASE_DESIGN_E.md`)
- the search answers several times faster, with the same results in the same order: published
  snapshots are unpacked once per entry instead of once per tool and category, and each text is
  broken into words once per search instead of up to five times. No migration
- history of AI: six passages that stayed too close to the wording of their source are written anew
  or marked as a quotation, in German and English
- Prompt Studio: one field for the AI tool instead of tool, agent and model. The tool
  sets what follows from it; the model is asked only where a tool offers a choice
- Prompt Studio: a template shows an input for each of its placeholders at once
- Prompt Studio: an order for an agent no longer stays when the area of use changes to
  one it does not fit, and the check counts nothing before something was written
- use cases are now called **Practical Examples** ("Praxisbeispiele") everywhere:
  website, search, Studio and structured data. Addresses stay as they are
- the audience of a practical example is optional; it no longer has to name a person
- the 31 categories of the AI tools are a selection beside the search and a list of
  links below the tools, instead of a wall of buttons before the first tool. Selection
  and "Can be used for free" apply at once
- similar guides, use cases, templates and tools need a reason: a link, or something
  in common that sets them apart. The lists are no longer filled up with the newest
  pages, and the example person of a use case no longer decides
- the catalogue finds tools like the search of the website: words of the text instead
  of its HTML, typing errors included, the best result first
- the free filter includes "Completely free" and "Freemium"; categories without a
  public tool are not offered; languages name the reader's own first
- Studio: the tool form puts visibility and address behind a disclosure and marks
  plans and affiliate data as internal; language codes are checked; categories, tags
  and terms refuse a name that exists; new language versions of a term start with the
  topic of their language; tags in use are listed; tags ignore case
- the header has an account menu with a person's own pages, waiting reviews and signing
  out, and a language menu that names each language in itself and works without
  JavaScript; the way into the Studio stands in the main navigation for those who
  may use it, and the second row of links is gone
- Google Tag Manager and Analytics load only after consent to statistics; before,
  they loaded at once and sent a request without cookies. Cookie policy and privacy
  policy (version 1.2) say so in both languages
- htmx and Klaro come from our own server instead of jsDelivr and KIProtect; before
  consent to statistics, a page contacts no other host
- `/sitemap.xml` is an index of both languages; the sitemaps also list overviews and
  the home page, and tools only in languages they are translated into
- the preview picture for social networks is a JPEG of 45 KB instead of 1.6 MB
- glossary: one compact alphabetical list, one search with the same rules and order
  everywhere, filters that keep each other and are part of the address; terms from
  before the editor are shown and compared with proper paragraphs, their stored
  texts are unchanged
- the roadmap has left the home page, because everything on it is there; "Suggest an
  idea" stays. The privacy policy is version 1.3
- subjects of account e-mails have no prefix any more; the sender is called
  "MentoroAI" unless `DJANGO_DEFAULT_FROM_EMAIL` brings a name
- "Prompt Studio" takes the place of "Prompts" and "Comparisons" in the menu; the
  addresses of the prompt library stay
- the browser tests send nothing to Google any more
- one design system for website and Studio: colours for light and dark, type,
  cards, lists, forms, header and footer; pages fit from 320 pixels on,
  also with text twice as large
- the home page starts with what MentoroAI offers; current content follows
- the German interface says "du" everywhere, on the website, in the Studio and in
  e-mails and in the cookie dialog; legal pages keep their wording
- code blocks are copied exactly as written; prompts are still copied as plain text
- the language buttons in the Studio switch the interface; before, they led back
  to the same page in the same language
- every heading in an outline has an anchor of its own, whatever ids a text holds
- smaller fonts for Latin text; the complete files load only when needed
- account, newsletter and error pages have their own browser titles
- tags no longer need a web address; it is derived from the name
- editorial roles: authors and editors work on their own content, editors
  additionally review submitted content of others, admins manage everything
- the Django Admin is reserved for technical administration; editorial models
  were removed from it for all roles
- the Editorial Workspace became part of the Studio, its addresses redirect
- editing published content leaves the public page untouched until the next
  publication, now including sections, links, tools and tags, and everywhere:
  related content, starter guide, search, sitemaps and language links
- restoring a version brings the content back exactly, as a draft; status and
  approval do not come back with it
- content approved earlier without a record of the approved version has to be
  submitted again before it can be published
- the SEO check asks for technical admin access instead of staff status alone
- links to other websites always open in a new tab, in texts written in the Studio
  too; stored texts are unchanged, links within MentoroAI stay in the same tab

### Fixed

- links in the coloured notices of a text: a term of the glossary was nearly white on yellow in dark
  mode (1.2:1) and dark on blue, green and red in light mode. Links there now have the colour of the
  text around them. Links in every notice are underlined, and the line reaches 3:1 on every ground
- the menus of language and account no longer stand open all the time in browsers from before 2024
  that do not know popovers
- a message that concerns a whole form, such as a wrong password, is announced by screen readers on
  all account pages
- text no longer jumps when the fonts arrive: a font of the device with the same measures keeps the
  place, and nothing has to be loaded in advance
- the cookie dialog has a name, takes the focus, keeps it and gives it back
- every text in the cookie dialog has at least 4.5 to 1; its switches show their state and the focus,
  also in high contrast mode. Choices, texts and consent are the same, all three buttons are equally strong
- the cookie dialog links to the privacy policy, which can be read before the choice
- signing in leads back to the page one came from, only within this website
- two people who save the same title at the same moment both get their entry
- a press on the bar of a block in the editor no longer misses while the bar is drawn anew
- the fields for first and last name in the account offer the data of the browser
- a tool or category with a German name only made the English catalogue, the Prompt Studio, the
  prompt list, practical examples with the tool and its own page fail with an error, and left
  cards of similar tools without a name to click on. The English pages now show the German text, as the German ones always did
  with English texts
- `content_structure_report` no longer stops with "cannot execute DELETE in a read-only
  transaction" when the cache table on the server is full
- further pages of lists were kept out of search engines, and with them most ways
  to tools and terms; searches and filters still are
- login, account and newsletter pages asked to be indexed
- the former address of the starter guide, which search engines still show, leads to
  its new one instead of a missing page
- `seo_check --links` stopped after 300 links; it now follows all of them
- `og:type`, picture description, author and dates were missing in the metadata;
  use cases used a type that does not exist at schema.org
- glossary: "Überwachtes Lernen" stood behind "Z" and was missing under "U"; HTML
  tags were searched; two lists of results at once; the language switch did not
  find an unlinked term with the same address
- the open language list in the header is opaque and marks the current language
- browser titles and descriptions of legal pages follow the language of the page;
  a missing page says so in its title
- wrong or uneven German texts, such as "Mit Google anmelden" on the sign-up page
- the overview of content areas names a guide and a use case that exist and no
  longer promises screenshots; the German privacy policy says "Sie" throughout
  and "Do Not Track" untranslated, the cookie policy spells "Forgery" correctly
- tools show Swedish, Danish, Finnish, Norwegian and Czech by name, not as a code
- `manage.py` commands warn when compiled translations are missing or older than
  their sources (`mentoroai.W001`)
- the notice and counter for review results disappear once nothing is left to do,
  for example because the approved content was published

### Removed

- the fonts DM Sans and Inter, the former preview picture, and a forgotten copy of the Tailwind program
  that put 538 unused classes into the stylesheet
- rating and "Featured" badge of tools on the website; rating, tags and "Freemium" in
  the tool form. The stored values are kept
- `/glossary/autocomplete/` and an unused glossary API view; the list answers both
- comparisons as public and editable content. Their addresses answer 410; texts,
  versions and images stay stored (`docs/COMPARISONS_RETIREMENT.md`)
- editorial admin forms, admin bulk actions and the previous image upload
  endpoints

### Security

- nh3 sanitizes rich text instead of bleach, which is no longer maintained and has a known
  vulnerability without a fix. Same contract, same pages, about nine times as fast. Links to `data:`
  addresses are no longer accepted. The few differences: `docs/RICHTEXT.md`
- structured data escapes `<`, `>` and `&`, so a stored text cannot end the script
- all known vulnerabilities with a fixed version closed: Django 5.2.20,
  django-allauth 65.23.4, Django REST framework 3.18.3, Pillow 13.0.0,
  cryptography 50.0.2, PyJWT 2.15.1, django-filer 3.6.0, gunicorn
  26.2.0 and the packages they bring along
- TinyMCE 8.12.0 instead of 7.8.0, copied from its npm package to
  `static/tinymce`: version 7 gets no public updates any more
- login limits count the address nginx reports; the proxy has to send
  `X-Forwarded-For` (`DJANGO_TRUSTED_PROXY_COUNT`, default 1)
- Klaro is loaded with a checksum
- removed because nothing uses them: django-imagekit, django-fsm-2-admin,
  django-tinymce, autoprefixer, postcss, and the forms and line-clamp plugins;
  svglib, reportlab and pycairo are no longer needed
- newsletter sign-ups are limited by the same client address as logins; before,
  a client could make one up
- `make security` and a GitHub workflow check Python and npm packages, dependency
  conflicts, the delivered TinyMCE and our own code (`docs/SECURITY_CHECKS.md`)
- registration can be opened and closed with `DJANGO_ACCOUNT_SIGNUP_ENABLED`, still
  closed by default, and is prepared for bots: a hidden field, 10 attempts an hour per
  client address, now also through Google and GitHub, and 50 new accounts a day in
  total (`docs/REGISTRATION.md`)
- an address that GitHub reports as unconfirmed has to be confirmed here; before, it
  counted as confirmed, so an account could carry somebody else's address
- password reset and further addresses of an account send fewer e-mails per hour, so
  nobody can flood strangers through our server; a page of our own says "Too many attempts"
- rate limits no longer get lost when many addresses are counted at once

---

## [1.0.0-beta-11] – 2026-07-31

### Added

- shared, surface-independent editorial action primitive (`apply_editorial_action`,
  `core/editorial_actions.py`): the Django Admin and the Editorial Workspace now
  delegate to the same code for submit-for-review, request-rework, approve,
  publish, archive and restore, instead of two implementations that only agreed
  on a status string
- explicit, leak-free publish-marker scope: `last_published_revision_id` is now
  set from a bounded `ContextVar` scope after `django-reversion` has actually
  written the revision's versions, on both surfaces — an Admin bulk selection
  keeps landing in one shared revision, a Workspace action opens its own
- complete rework/resubmit loop in the Editorial Workspace: an editor must give
  a reason for "Request rework" (empty or whitespace-only is rejected), the
  reason is stored as part of the revision, the author sees it in "My Content"
  and can resubmit for review through the same workflow contract — for Guide,
  Prompt, Use Case and Comparison alike
- review and approval bindings for Guide, Prompt, Use Case and Comparison: a
  submitted review and a granted approval are now bound to the concrete
  revision they were given for (`review_revision`, `approved_revision`),
  instead of being a status value that any later edit could silently outdate
- Prompt review payload v2 with a stored payload fingerprint
  (`review_payload_fingerprint`): the reviewed state of a prompt is captured
  canonically, so a later content change invalidates the approval instead of
  publishing something that was never reviewed
- live-author snapshot for Prompt (`live_author`): the author name shown on a
  published prompt is frozen at publish time and only changes on a conscious
  republish, so renaming an account no longer rewrites already published pages
- draft-preview and object-reference hardening for the admin preview
  endpoints: an unsupported language, a missing translation and an object the
  requester may not preview all fail closed with the same 404
- public tool filter: public guide, prompt and use-case output resolves tools
  exclusively through `Tool.objects.public()`, so non-public or archived tools
  can no longer surface in published editorial content

### Changed

- content titles in "My Content" and the Review Queue open the Django Admin
  change form in a new tab (`target="_blank" rel="noopener noreferrer"`)
- the Editorial Workspace remains workflow-only: content creation and editing
  continue to be handled exclusively in Django Admin; a planned Workspace
  editing surface was intentionally not adopted

### Notes

- Prompt keeps its specialised submit/approve/publish contract (review
  payload, fingerprint, review/approval bindings, live-author snapshot)
  unchanged; the shared primitive above does not replace it
- `last_published_revision_id` still stores a `reversion.Version` id despite
  its historical name, not a `Revision` id; a published live snapshot stays
  visible while new draft/review changes are prepared internally
- Exact Reversion and Recovery remain Django Admin functions; Archive/Restore
  are available to Author/Editor per the existing role contract, Hard Delete
  stays Admin/Superuser-only
- tool deletion in the Admin is blocked while a `ComparisonToolEntry` still
  references the tool (single and bulk delete); a plain direct
  `Guide.tools`/`Prompt.tools`/`UseCase.tools` membership is not an additional
  delete blocker
- rich-text content continues to go through the existing `bleach`-based
  central sanitizer and TinyMCE editor/upload endpoint; workspace-rendered
  editorial text (e.g. rework reasons) uses plain Django autoescaping, never
  `mark_safe`
- Admin draft preview remains an Admin-only feature for Guide, Prompt, Use
  Case and Comparison — the Editorial Workspace has no preview route
- test loader inventory at the end of this cycle: 4,019 collected tests,
  4,019 unique IDs, 0 duplicates (up from an earlier full-suite validation of
  3,914 tests / 0 failures / 0 errors / 0 skips taken mid-cycle); the final
  editorial-workspace state was verified with a focused ~166-test scope run
  normally, `--reverse`, and with two `--shuffle` seeds — not a repeated full
  suite
- Beta 11 includes six schema and data-backfill migrations across the
  Comparison, Guide, Prompt and Use Case editorial models: `review_revision`,
  `approved_revision` and `review_payload_fingerprint` are added to all four
  root types, Prompt additionally receives the review-payload v2 data
  migration and the `live_author` snapshot field with its backfill
- no new dependencies: `requirements.txt` is unchanged against `dev`
- Beta 11 establishes the editorial review, preview, revision, publishing,
  and snapshot foundation. Final role-ownership hardening and editorial
  workflow notification badges are scheduled for Beta 12 and are required
  before the next production release.

---

## [1.0.0-beta-10] – 2026-07-21

### Added

- global full-text search across tools, guides, prompts, use cases and comparisons, in English and German
  (`/en/search/`, `/de/search/`), using PostgreSQL full-text search (`websearch` queries, title/summary/body
  weighting) rather than a naive substring match
- global search entry point in both the desktop and mobile navigation, replacing the earlier search placeholder
  dialog

### Changed

- search results are strictly language-bound: a result only surfaces the public, published revision of a guide,
  prompt, use case or comparison, and a tool only matches on its actual translation in the requested language
  (no cross-language fallback used as a search index)
- a failing search fails closed: the visitor sees a plain "temporarily unavailable" state (HTTP 503) with no
  technical detail, and no partial result list is ever shown
- editorial card intros/teasers (guide, prompt, use case and comparison cards, including the homepage "latest
  content" section) are shortened by one shared, word-boundary-safe function instead of each call site cutting
  text on its own; a card only ever appends `...`, and only when the text was actually shortened

### Fixed

- editorial card intros could be cut off mid-word with no `...` marker, and adjacent rich-text blocks could be
  glued together into a single run-on sentence in the homepage "latest content" section and in related-content
  sections on guide/prompt/use-case/comparison detail pages
- a pre-existing, order-dependent catalog test failure caused by ambient search-page language state leaking
  between tests

### Notes

- the search page is server-rendered, needs no JavaScript, and is marked `noindex,follow` and excluded from the
  sitemap
- search snippets (the excerpt shown per result on the search results page) keep their own, pre-existing
  ellipsis convention (`…`) and are a separate mechanism from the editorial card intro shortening (`...`)
- the glossary is not part of the global search
- no migrations, no new dependencies

---

## [1.0.0-beta-9] – 2026-07-20

### Added

- roadmap "what's coming" dialog on the homepage, with an accessible name (`aria-labelledby`), autofocus on open and focus returned to its
  trigger on close
- shared `_editorial_card.html` component unifying guide/prompt/use-case/comparison list cards, homepage "latest content" teasers and every
  related-content section (replaces the former `_teaser_card.html`/`_guideitem_card.html` duplicates)
- shared pagination partial (`partials/pagination.html`) used by the catalog and every paginated editorial list, with `<nav>`, `aria-label`
  and `aria-current`
- grouped, labeled catalog filter panel (search, free-tier checkbox, category) with a visible active-filter summary and a "reset"/"clear
  all" escape hatch
- `.reading-column.prose` (70ch) for long-form guide/prompt/use-case/comparison/tool body content
- scoped `.touch-target` utility raising mobile tap targets to ~40px on header login/logout, catalog/comparison filter Search and Reset, the
  tool-card website link, the prompt copy button, and glossary A–Z/pagination controls — without any global `.btn`/`a` override
- screen-reader-only title context on repeated "Read more"/"Weiterlesen" card links, so they read as distinct links rather than identical
  ones in a links list

### Changed

- theme tokens and surface colors recalibrated for consistent contrast in light and dark
- mobile root font-size restored to a 16px baseline; typography scale (`page-title`, `page-lead`, `section-title`) and detail-page reading
  headers unified across all content types
- main navigation, mobile menu (now with a dedicated scrim) and detail-page shells unified across guides, prompts, use cases and
  comparisons; desktop nav is sticky, mobile nav is not
- homepage section order reprioritized for returning users (current content and personalized recommendations promoted ahead of the area
  overview)
- decorative icons (theme toggle, search) hidden from the accessibility tree; `role="button"`/`aria-pressed` removed from plain navigating
  links (header login/logout, glossary navigation, starter guide and author-info CTAs) that carried no real toggle state

### Fixed

- comparison list `q`/`query` query-parameter mismatch that broke pagination on filtered results
- German homepage translation inaccuracies

### Notes

- 1.0.0-beta-9 closes with a dedicated read-only UI regression audit across all public page types, both languages, light/dark, and
  320–1920px — no additional Beta 9 regressions or dead Beta 9 code were found; a pre-existing (pre-Beta-9) horizontal-overflow gap for wide
  tables inside rich-text body content on narrow viewports was identified and is tracked separately, not fixed in this cycle
- no migrations, no new dependencies

---

## [1.0.0-beta-8] – 2026-07-19

### Added

- search placeholder dialog ("Search is coming soon") in the main navigation
- theme switching with persisted preference (`localStorage`, key `mentoroai-theme`) and system fallback
- dynamic public inventory (tool/category/guide/prompt/use case/comparison counts) for homepage and footer
- semantic, grouped global footer (Explore / Browse categories / Start here / Legal)
- explicit starter guide resolution via `is_starter` instead of a hardcoded slug
- sticky desktop navigation (`lg` and up; mobile navbar stays static)
- active-section highlighting in the main navigation

### Changed

- mobile navigation now uses the DaisyUI dropdown; dead drawer JavaScript removed
- accessibility basics: skip link, `#main-content` landmark, dialog focus handling
- public guides, prompts, use cases and comparisons are filtered strictly by language — no cross-language fallback on lists, detail pages,
  related content or counts
- public URLs, titles, intros, bodies and teasers are resolved from the live snapshot instead of the current (possibly draft) translation
- related guides/prompts/use cases/comparisons are language-safe
- related use case persona ranking is case-insensitive, explicitly language-scoped and no longer awards a point for two empty personas
- public inventory cache key versioned to `v5` as the count semantics became language-strict

### Fixed

- prompt copy button layout
- foreign-language content rendered under the wrong URL prefix
- draft slugs publicly reachable
- HTTP 500 on guides without a translation in the active language
- broken comparison language-switcher targets
- empty related comparison cards
- order-dependent navigation/context-processor tests
- sitemaps were language-independent while their URLs were generated under the active language prefix, so single-language content was listed
  in both `/en/sitemap.xml` and `/de/sitemap.xml` — producing 404 targets (foreign-language slug under the wrong prefix) and
  malformed `<loc>` entries (`https://<domain>#`) for content without a translation in that language
- aligned scheduled tool visibility across catalog, detail pages, category counts, inventory and sitemaps: a tool with a
  future `published_at` was correctly hidden from the catalog list and the counts, but was still reachable under its detail URL, shown in
  the homepage featured-tools row, and listed in both sitemaps

### Deployment / Operations

- production uses `DatabaseCache` with the table `mentoroai_cache_table`; the table must exist before first use — Django only creates it
  automatically in the test setup, so `python manage.py createcachetable` is required on deploy (idempotent)
- no migrations and no new dependencies in this release cycle

---

## [1.0.0-beta-7] – 2026-07-18

### Added

-

### Changed

- replace Cookiebot CMP with Klaro Open Source solution
- minor UI improvements
- removing recommended_items from home view

### Fixed

- minor fixes and improvements
- update Klaro Cookiebanner texts

---

## [1.0.0-beta-6] – 2025-12-14

### Added

- error pages (400,403,404,500)
- comparison added to services functions
- Google Analytics 4 completely converted to Google Tag Manager

### Changed

- update for rich text layout examples page
- rework Comparison Views and Templates
- minor UI updates
- Comparison Data model
- Metadata
- Direct GA4 tracking removed from templates
- Privacy and cookie information adapted to new tracking architecture

### Fixed

- editorial workflow

---

## [1.0.0-beta-5] – 2025-12-07

### Added

- User Signup enabled
- add author and date information to editorial list and detail sites
- Richtext / TinyMCE Safelist
- Richtext Layout Notes and layout snippets for Authors
- tool cards for used tools in use cases.
- fonts for project.

### Changed

- update editorial backend
- update editorial templates
- update editorial groups permissions
- centralize admin object permissions and setup permissions for objects and Roles
- update to Django 5.2.9
- minor UI improvements
- richtext ALLOWED_TAGS and ALLOWED_ATTRS
- templates

### Fixed

- fix and optimize SEO
- behavior for published date for Editorial Objects to not be updated after changes.

---

## [1.0.0-beta-4] – 2025-11-30

### Added

- Tools Content

### Changed

- Optimizations for Tool-Dataset-System
- minor UI updates
- Glossary & Tools robustness improved
- Static / Media / White Noise Setup cleaned up
- Server Rate limiting optimized

### Fixed

- fix and optimize SEO
- TinyMCE: Image-Upload issue (CSP blob:) fixed

---

## [1.0.0-beta-3] – 2025-11-23

### Added

- rebuild Tools pages (list and detail)
- missing reversion usage for editorial workflow in usecases app
- Google Analytics
- Cookie Banner

### Changed

- Final step for user account management Dashboard and user registration.
- minor UI updates
- Update Tool Data model

### Fixed

- missing translation for badges

---

## [1.0.0-beta-2] – 2025-11-18

### Added

- minor UI updates
- add impress information

### Changed

- remove jsdeliver CDN for htmx, instead self hosted.

### Fixed

- bugfixes for Comparison Category select dropdown
    - every category were shown twice due to translation query issue
    - the category value causing a server error due to wrong query handling.
    - limit selectable categories to only available categories in available comparisons.
- bugfixes for wrong url links
- editorial fix where last published live version was not shown when article is set back to review.
- fix for missing compression and versioning of static files

---

## [1.0.0-beta-1] – 2025-11-13

### Added

- First public **Beta release** of the MentoroAI platform.
- Complete **multilingual content framework** (German/English) using *django-parler*.
- Core applications:
    - **Catalog** – Overview of AI tools with detailed tool pages.
    - **Glossary** – AI terminology database with categories.
    - **Guides** – Structured, multi-section learning guides.
    - **Prompts** – Curated prompt library with categories.
    - **Usecases** – AI use cases with filtering, categories, and tool assignments.
    - **Compare** – Tool comparison system.
- **i18n language switcher** with smart slug translation and fallbacks.
- **Django Admin enhancements**: translation tabs, inline editing, improved list and detail views.
- **Editorial system**: State machine with Roles and Rules for Editorial Workflow.
- **Tailwind CSS + DaisyUI theme** with dark/light mode.
- **Responsive frontend layout** with optimized cards, lists, and detail pages.
- **PostgreSQL integration** for development and production.
- **Newsletter system**: Allow to subscribe und unsubscribe with email.

### Changed

n.a

### Fixed

n.a.

---

## Versioning Notes

This project follows **Semantic Versioning 2.0.0**:

- **MAJOR**: incompatible API changes.
- **MINOR**: new features without breaking changes.
- **PATCH**: bug fixes.

Current version: **1.0.0-beta-11**.<br>
Breaking changes may still occur before the stable 1.0 release.
---

**Author:** Maik Kusmat  
**Repository:** [github.com/maikksmt/mentoro-ai](https://github.com/maikksmt/mentoro-ai)
