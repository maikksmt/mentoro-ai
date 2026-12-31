# Search engines and AI search (SEO, GEO)

What makes MentoroAI findable, and what new pages and texts have to keep. Sources were
read in December 2026; check them again before changing a rule.

Three labels say how well a measure is supported:
**documented** (the provider says so), **sensible** (good for readers, no promised effect),
**experimental** (no reliable evidence).

There is no separate technique for AI answers. Google says that its AI features use the
ordinary index and need no special files, markup or texts
([guide](https://developers.google.com/search/docs/fundamentals/ai-optimization-guide)).
GEO, AEO and LLMO therefore mean here: reachable HTML, clear structure, own and verifiable content.

## 1. Technical rules

### One place for metadata

Every public view inherits `core.views.SeoMixin` and calls `build_seo()`. It fills title,
description, canonical, robots, hreflang, Open Graph and JSON-LD, which
`templates/partials/_seo_meta.html` renders. Templates write no such tags themselves.

### What is indexed

| Page | Indexed | Canonical | How |
|---|---|---|---|
| Detail pages, overviews, home, history, legal | yes | itself | default |
| `?page=2` and further | yes | itself, never page 1 | `build_seo()` ([Google](https://developers.google.com/search/docs/specialty/ecommerce/pagination-and-incremental-page-loading)) |
| `catalog/?category=…` with three tools or more | yes | itself | `Category.MIN_TOOLS_FOR_SEARCH`; own title and description |
| Other filters, searches, combinations | no | the overview | `noindex,follow` |
| `?q=`, `?letter=`, `?free=`, Prompt Studio with parameters | not crawled | | `robots.txt` |
| Tool without a translation in the language of the page | no | itself | `noindex,follow` |
| Accounts, newsletter, Studio, `/ops/`, admin | no | | `NOT_FOR_SEARCH` in `core/seo/context.py` |
| `/de/offline/`, `/en/offline/` | no | | `noindex`; linked nowhere (`docs/OFFLINE.md`) |
| Drafts, scheduled content | 404 or login | | editorial workflow |

`robots.txt` protects nothing. A page listed there cannot be read, so a `noindex` on it
is not seen either. Private content is protected by login and permission.

A published address stays. There are no automatic redirects for changed slugs: changing one
means a 404 for everyone who linked or indexed the old address. The only exception is the
former address of the starter guide (`guides/views.py`). Check the Search Console before
changing one.

### Languages

German and English have separate addresses, each with its own canonical. `hreflang` names only
languages that are online, always both ways and including the page itself; `x-default` is the
English page when there is one. A canonical never points to the other language.

### Sitemaps

`/sitemap.xml` is an index of `/de/sitemap.xml` and `/en/sitemap.xml`. They contain exactly
what is online in that language, under the published address, also while a new version is being
edited (`live_i18n`). `lastmod` is the date of the published version, or missing when there
is none; it is never "now".

### Feeds

`/de/feed/` and `/en/feed/` each hold `rss.xml` and `atom.xml` with the same 30 latest
publications and changes (`core/feeds.py`): guides, practical examples and prompt templates that are
online in that language, from the published snapshot. The date is the one of the publication, so
drafts and technical changes move nothing. Publishing again moves an entry to the top, in every
language it is online in. The identifier never changes, not even with the address, so a
reader updates the entry instead of showing it twice; RSS carries the date of the change as
`atom:updated`. Tools and glossary terms are left out: they have no publication step. Answers are checked by their
content each time (`no-cache` with an `ETag`), so withdrawn content is gone at once.

### Structured data

`core/seo/schema.py` holds the shared parts. `Organization` and `WebSite` have fixed
identifiers (`/#organization`, `/#website`) to which everything else refers.

| Page | Type | Effect at Google |
|---|---|---|
| All | `Organization`, `WebSite`, `BreadcrumbList` | breadcrumbs documented, organisation documented |
| Guides, practical examples, AI history | `Article` | documented |
| Tools | `WebPage` about a `SoftwareApplication` | none: a rich result needs price and rating |
| Glossary, terms | `DefinedTermSet`, `DefinedTerm` | none, semantic only |
| About MentoroAI | `AboutPage` about the `Organization` | none, semantic only |
| Overviews | `CollectionPage` with `ItemList` | none, semantic only |

- Only what the page shows. No ratings, reviews, qualifications or authors we do not have.
- The stored `rating` of tools has no published method. It is shown nowhere and stays out.
- No `FAQPage`, no `HowTo`: no benefit for this site.
- Strings from the database pass the `jsonld` filter, which escapes `<`, `>` and `&`.

## 2. Crawlers

| Crawler | Purpose | Honours robots.txt | Today |
|---|---|---|---|
| Googlebot | search, AI Overviews, AI Mode | yes | allowed |
| Google-Extended | token, no crawler: Gemini training and grounding, not Search | yes | allowed |
| Bingbot | search, Copilot | yes | allowed |
| OAI-SearchBot | ChatGPT search | yes | allowed |
| GPTBot | OpenAI training | yes | allowed |
| ChatGPT-User | fetch on a user's request | may not apply | allowed |
| Claude-SearchBot | Claude search | yes | allowed |
| ClaudeBot | Anthropic training | yes | allowed |
| Claude-User | fetch on a user's request | yes | allowed |
| PerplexityBot | Perplexity search, no training | yes | allowed |
| Perplexity-User | fetch on a user's request | generally not | allowed |

Sources: [Google](https://developers.google.com/search/docs/crawling-indexing/google-common-crawlers),
[OpenAI](https://developers.openai.com/api/docs/bots),
[Anthropic](https://support.claude.com/en/articles/8896518-does-anthropic-crawl-data-from-the-web-and-how-can-site-owners-block-the-crawler),
[Perplexity](https://docs.perplexity.ai/docs/resources/perplexity-crawlers).

- Search and user requests stay allowed: they bring readers and citations.
- **Training is the owner's decision.** On 28 December 2026 Maik decided to keep allowing it.
  Changing it means a group per bot (`GPTBot`,
  `ClaudeBot`, `Google-Extended`). A bot with its own group ignores the `*` group, so the
  private paths must be repeated there. The search bots are separate and stay unaffected.
- No exception from rate limits or security rules because of a user agent; anyone can send one.
  Where an exception is needed, verify by the published IP lists or reverse DNS.

### llms.txt: not offered

**Experimental.** No provider named here has committed to reading it, Google says it is not needed,
and [Ahrefs found](https://ppc.land/llms-txt-adoption-rises-8-8x-but-97-of-files-get-zero-ai-requests/)
that 97% of such files received no request in May 2026. It would be a second, bilingual list of
content to maintain beside sitemap and overviews. Look again when a provider documents its use.

## 3. Texts

These points add to the editorial standard. They are for readers first.

- The first sentence answers the question or defines the term, and is understandable alone.
  The short definition of a term is a full sentence: "A token is …".
- The description in search results comes from the beginning of the text. There is no
  required length and no keyword density; long ones are cut at a word.
- One page per subject. Name synonyms in the text instead of creating a second page.
- Figures, dates and disputed statements link to the primary source. Things that change carry
  their date ("as of December 2026").
- Own experience is what others cannot copy: tested prompts with results, limits found, screenshots.
- Headings say what the section answers. No question blocks written for machines.
- Link to related terms, guides and tools in the same language, with words that say what is there.
- Change the date of a text only with a real change.
- Say who wrote it. Say where AI helped if readers would expect to know.

### Subjects

The existing categories, tags and relations carry the structure
([INFORMATION_ARCHITECTURE.md](INFORMATION_ARCHITECTURE.md)); no new models and no landing
pages without content of their own. Each subject has one guide as its entrance. It links to its
terms, tools and practical examples, and they link back.

| Subject | Entrance | Belongs to it |
|---|---|---|
| AI basics | starter guide | terms of basics and models, AI history |
| Generative AI | guide | terms of language and image models, tools for text and images |
| Prompt engineering | guide on prompts | Prompt Studio, templates, prompt terms |
| Local models | guide | terms such as quantisation and open weights, local tools |
| AI tools | catalog, its category pages | guides on choosing a tool |
| AI agents | guide | terms such as agent, tool use, MCP |
| Everyday life and work | practical examples | templates, matching tools |
| Software development | guide | coding tools, practical examples |
| Security and privacy | guide | terms such as anonymisation, prompt injection |

Before writing, search the site: a term explains *what*, a guide *how*, a practical example *for what*.
Two pages answering the same question compete with each other. Tool pages list the published
guides and practical examples that use the tool, so assigning tools in the Studio creates the links.

### Trust

E-E-A-T describes quality; it is not a score. Shown today: author, dates, sources of the AI
history, legal notice, contact, open source, and the page "About MentoroAI" (`/de/about/`,
`/en/about/`): how texts are made and what AI does, how tools are selected, independence and
where to report mistakes. Every sentence there is a public promise. Maik confirmed them on
28 December 2026. Change one only with the owner's word, and change it as soon as it stops being
true, for example before the first affiliate link goes online.

## 4. Speed

Targets at the 75th percentile of real visits
([Google](https://developers.google.com/search/docs/appearance/core-web-vitals)): LCP 2.5 s, INP
200 ms, CLS 0.1. Laboratory values find causes; they do not replace field data, and with
few visitors missing field data means nothing. Images need width and height, below the first screen
`loading="lazy"`. New scripts and fonts need a reason.
Until the two fonts of every page have arrived, a font of the device stands there, scaled to the same
measures (`Lexend Fallback` and `Source Sans 3 Fallback` in `assets/css/input.css`). Without that, the
page on the history of AI moved by 0.24 when they arrived, with it by 0.002 or less. **Do not preload
the fonts instead:** over a slow connection (1.6 Mbit/s, gzip) their 70 KB held back the stylesheet of
41 KB, so the first text came 0.3 s later, and in the Prompt Studio the editor did too.
The fonts are the complete files of their authors, 240 KB for a first visit instead of 70 KB in parts,
because of their licences (`static/fonts/README.md`). Measured over the same connection on 31 December 2026,
median of five to seven runs: the first and largest text come as early as before (0.9 s), nothing moves, but
the editor of the Prompt Studio is ready after 2.7 instead of 2.2 s. Naming its modules with
`modulepreload` was tried and left out: 0.2 s sooner there, 0.1 s later for the first text.
Google Tag Manager loads only after consent to statistics (`js/klaro/config.js`), so it costs
no one else anything.

### Pictures for shared links

`core/seo/utils.py` decides, in this order:

1. the picture of the entry itself (`hero_image_url`). The views ask for it, but no model has one yet
2. a picture of the page: the history of AI has `static/img/ai-history/og-de.jpg` and `og-en.jpg`
3. `static/img/og-de.png` or `og-en.png`, after the language of the page

Pictures 2 and 3 have 1200 × 630 pixels. The address is always absolute. X takes the picture from
`og:image`, so there is no `twitter:image`. The logo of the organisation in structured data is `static/img/logo-512.png`.
Networks keep a preview for days or weeks. After a change, their own tools fetch it again
(for example the Sharing Debugger of Facebook and the Post Inspector of LinkedIn).

### Images

| Images | Delivered | Decision |
|---|---|---|
| Tool logos | 128 pixels, 1 to 5 KB, shown at 40 and 64 | nothing smaller would help |
| History of AI | AVIF and WebP in several widths | unchanged, see `docs/AI_HISTORY.md` |
| Uploads in texts | WebP with 640 and 1280 pixels beside the original | `core/image_variants.py`, `core/richtext/images.py` |

The copies are made once, at the upload, at most two for each image and only when they save a tenth and 8 KB. No
request of a visitor ever makes one. A 12 megapixel photo takes 0.2 seconds and 100 KB. They go when
the image is deleted. The page adds `srcset`, `sizes` and the missing width and height; all images but
the first of a text load when they come near. Stored texts stay as they are. For uploads
from before: `manage.py build_image_variants` counts, `--apply` makes the copies.

### Caches

| What | Kept | Why |
|---|---|---|
| `/static/` | one year, `immutable` | the name contains the content |
| `/media/` | no instruction, so each browser guesses | names are never used twice; nginx may say `expires 7d;` in its `location` |
| Feeds | checked each time by `ETag` | withdrawn content is gone at once |
| Pages | not at all | they hold the visitor's token and menus; the server needs 25 to 95 ms (test machine) and 3 to 23 queries, none of them once per entry |
| Counters and footer | 5 minutes on the server, dropped with every publication | `core/services.py` |

A cache for whole pages would have to keep signed-in people, languages and planned
publications apart for a gain of a few hundredths of a second, so there is none
(`core/tests/test_shared_caches.py`).

### Before and after, 29 December 2026

Chromium against a local server with gzip and production files, the same database for both versions.
"Phone": 390 pixels at triple density, 1.6 Mbit/s, 150 ms, processor four times slower. Median of three
runs; the first row on the phone is a single run.

| Page | | Loaded | Requests | Images | LCP | CLS |
|---|---|---|---|---|---|---|
| Guide with three 12 megapixel photos, phone | before | 3521 KB | 18 | 3251 KB | 17.3 s | 0.003 |
| | after | 436 KB | 16 | 183 KB | 1.4 s | 0.000 |
| The same, desktop | before | 3522 KB | 19 | 3251 KB | 0.32 s | 0.000 |
| | after | 576 KB | 18 | 322 KB | 0.19 s | 0.000 |
| Home page, phone | before | 319 KB | 17 | 45 KB | 1.94 s | 0.000 |
| | after | 302 KB | 16 | 45 KB | 1.83 s | 0.000 |
| Tools, phone | before | 274 KB | 16 | 2 KB | 1.92 s | 0.000 |
| | after | 257 KB | 15 | 2 KB | 1.81 s | 0.000 |

The photos are a constructed case: on this day no published text contained an uploaded image. Pages without
one gain one request and 17 KB with each view, a catalogue of script texts that no script of
theirs used. Their LCP differs too little to call it an improvement.

## 5. Checks and monitoring

### Own check

```bash
python manage.py seo_check                     # every address of the sitemaps
python manage.py seo_check --links             # and where their links lead
python manage.py seo_check /de/ /en/catalog/   # only these
```

It ends with an error when something is wrong, and also reports canonicals, hreflang, duplicates,
structured data and agreement with the sitemap. The page `/ops/seo-check/` does the same
for a few addresses. Lengths are hints, not errors.

### Monthly, free of charge

| Where | What |
|---|---|
| Search Console | indexed pages and reasons, sitemap, queries with impressions but few clicks, Core Web Vitals |
| Search Console, generative AI report | impressions in AI features; no clicks or queries, and only with enough impressions ([help](https://support.google.com/webmasters/answer/16984139)) |
| Bing Webmaster Tools | crawling, search performance, AI Performance: citations, cited pages, grounding queries (samples) |
| Google Analytics | visits by source, see below |
| Question catalogue | section 6 |

In Analytics, add a channel group "AI search" above "Referral", source matching
`chatgpt\.com|chat\.openai\.com|perplexity\.ai|copilot\.microsoft\.com|gemini\.google\.com|claude\.ai`.
It counts too few visits: only visitors who agreed (nothing is sent for the others), only those with a referrer. Visits from Google's AI
Overviews appear as ordinary Google search. No further tracking service.

### IndexNow

Tells Bing and others about changes ([protocol](https://www.indexnow.org/documentation)); Google does not take
part. It speeds up crawling and promises no ranking. It takes its addresses from the sitemaps only.

1. Create a key, for example `python -c "import secrets; print(secrets.token_hex(16))"`,
   and set it as `INDEXNOW_KEY`. The site then serves `/<key>.txt`.
2. `python manage.py submit_indexnow --all` shows every address; with `--apply` it sends them once.
3. A daily cron job: `python manage.py submit_indexnow --apply` (changes of the last 24 hours).

## 6. Question catalogue

Ask the same questions every quarter, in a new private chat with web search on, in ChatGPT, Copilot,
Perplexity, Claude and Google AI Mode. Note date, system, whether MentoroAI is *cited*, *named* or
*absent*, the address, and who is cited instead.

| No. | German | English |
|---|---|---|
| 1 | Was ist MentoroAI? | What is MentoroAI? |
| 2 | Was ist Retrieval-Augmented Generation einfach erklärt? | What is retrieval-augmented generation in simple terms? |
| 3 | Was ist der Unterschied zwischen Token und Kontextfenster? | What is the difference between a token and a context window in AI? |
| 4 | Wie schreibe ich als Anfänger einen guten Prompt? | How do I write a good prompt as a beginner? |
| 5 | Kostenloses Prompt Studio ohne Anmeldung | Free prompt builder, no account, text stays in browser |
| 6 | Geschichte der künstlichen Intelligenz: Zeitleiste von Turing bis KI-Agenten | History of AI: timeline from Turing to AI agents |
| 7 | KI-Glossar für Einsteiger mit einfachen Definitionen | AI glossary for beginners with plain definitions |
| 8 | Welche KI-Tools gibt es kostenlos auf Deutsch? | Which free AI tools support German? |
| 9 | Wie nutze ich ein KI-Modell lokal auf meinem Rechner? | How do I run an AI model locally? |
| 10 | Was ist ein KI-Agent und was kann er? | What is an AI agent and what can it do? |
| 11 | Welche Daten darf ich in ChatGPT eingeben? | Which data should I not enter into ChatGPT? |
| 12 | Wie hilft KI beim Programmieren? | How does AI help with programming? |

Limits: answers change from one run to the next, with place, account, model and history. One run
is an impression, not a measurement; only a trend over several quarters says something.

**First sample, 28 December 2026.** One web search system, one run, questions 2, 4, 5, 6 (German) and
3, 5, 7 (English): MentoroAI absent in all seven. For the brand name, AlternativeTo appeared instead of
the site. A search limited to the domain showed only English addresses among the first ten.

## 7. Before a new kind of page goes online

- [ ] `SeoMixin` with title, description, breadcrumbs; canonical is the page itself
- [ ] in the sitemap, only when online and in the right language, with a real `lastmod`
- [ ] hreflang both ways; no translation, no reference
- [ ] main content in the HTML from the server, reachable by a link from an overview
- [ ] one `h1`; images with a description
- [ ] structured data only for what is visible
- [ ] drafts and filters stay out of the index
- [ ] `manage.py seo_check` without errors; tests in `core/tests/test_seo.py` extended
