# The History of Artificial Intelligence

A public topic page: `/de/ai-history/` and `/en/ai-history/` (Issue #128). It
is no guide and no editorial content: it has no author, no workflow and no row
in the database, and the Studio does not know it. Its content is changed
through the code, in a pull request like everything else.

- [AI_HISTORY_SOURCES.md](AI_HISTORY_SOURCES.md): which source carries which statement
- [AI_HISTORY_ASSETS.md](AI_HISTORY_ASSETS.md): where each picture comes from and what is allowed

## Where things are

| What | Where |
|---|---|
| View, metadata, links to glossary and guides | `content/views/ai_history.py` |
| Chapters: anchors, titles, periods, related terms and guides | `content/ai_history/chapters.py` |
| Timeline | `content/ai_history/timeline.py` |
| Profiles | `content/ai_history/people.py` |
| Pictures with captions, creators and licences | `content/ai_history/images.py` |
| Sources | `content/ai_history/sources.py` |
| Long texts, one file per chapter and language | `templates/content/ai_history/text/de/`, `…/en/` |
| Diagrams, one file for both languages | `templates/content/ai_history/graphics/` |
| Layout of the page | `templates/content/ai_history/page.html` and the `_*.html` beside it |
| Tags for the texts | `content/templatetags/ai_history.py` |
| Styles | `assets/css/base.css`, section "History of AI"; look of the page in `assets/css/input.css` |
| Sitemap | `AiHistorySitemap` in `core/sitemaps.py` |
| Tests | `content/tests/test_ai_history.py`, `e2e/ai-history.js` |

There is one layout. Long texts are a template per language, because whole
chapters are unreadable in a translation file. Short facts (titles, captions,
profiles) stand in Python as a pair `T("Deutsch", "English")`. Labels of the
interface and of the diagrams go through gettext like everywhere else.

## Writing

A chapter text is HTML with a few tags:

```django
<h3 id="foundations-neuron">Ein Neuron auf dem Papier</h3>
<p>Ein belegter Satz.{% cite "mcculloch1943" %}</p>
{% figure "perceptron" %}
{% graphic "neuron" %}
{% people "church" "turing" %}
{% turning "Titel" %}<p>Ein Wendepunkt.</p>{% endturning %}
```

- Both languages have the same elements in the same order. A test compares them.
- An `id` is part of public links and the same in both languages. Never rename one.
- A statement that somebody could doubt gets a source. A source that nothing
  cites is removed. Tests check both.
- Words follow `PRODUCT.md`: Du in German, plain sentences, a term is explained
  where it first appears.
- What a team did is not credited to one person. Setbacks and disputes belong
  to the story. A company's statement about itself is named as such.
- The outlook is separate and says that it describes open questions.

After a change to texts, sources or pictures:

```bash
python scripts/document_ai_history.py    # the two documents above
make makemessages && make compilemessages
npm run build                            # only after a change to styles
python manage.py test content.tests.test_ai_history
```

## Keeping it up to date

The page covers the time to the end of 2026 and shows the day on which the
research was completed (`RESEARCH_DATE` in `chapters.py`). That day changes
only after a real review, never to make the page look fresh. Structured data
therefore carries no publication or modification date.

For a review, chapter 8 and the conclusion come first. As of the research date
these points were open:

- the assessment of the machine proofs by mathematicians (Clay Institute)
- the appeal in GEMA v OpenAI
- the AI Act's rules for high-risk systems, due in December 2027 and August 2028
- the weaknesses in encryption announced in December 2026, without details
- the effects on employment, which are measured but not explained

A new year needs: the text in both languages, milestones, sources, the title
("to 2026") in the view and the template, the preview pictures `og-*.jpg` and
the research date.

## Design

**Idea.** An illustrated documentary, not a set of cards: one calm column of
text, history in the margin. Everything uses the tokens of `DESIGN.md`; blue
marks what can be followed and what was a turning point.

**Desktop.** The head puts the title beside a wide photo of a computer room
of 1957, a computer of the type on which the perceptron learned a year later. Below, the
outline stays on the left. The text keeps a readable width. Where the
chapter is wide enough, portraits and small pictures stand in a margin on the
right, beside the passage they belong to. Diagrams use text and margin
together. The width of the chapter decides and not the window, so large type
goes back to one column.

**Phone.** One column in the same order, with nothing left out. The outline is
folded and sticks below the header, so every chapter is two taps away. The
timeline runs downwards, and nothing scrolls sideways.

**Timeline.** 31 milestones, filled dots for turning points. Each title leads
to the passage in the text. Four lines can be shown on their own; the filter is
made of radio buttons and CSS and needs no JavaScript.

**Diagrams.** HTML and small SVG drawings without small print, so they grow
with the text size, follow the colours and can be read aloud. Below each
stands the same in words.

**Without JavaScript** the page is complete. `site.js` only marks the current
chapter in the outline and folds it again.

## Metadata

`SeoMixin` provides title, description, canonical address and hreflang. The
structured data is a `WebPage` with its eight chapters as parts, the publisher
and the period it covers, and no invented author. Each language has its own
preview picture. The sitemap lists the page once per language.

## Global search

The page does not appear in the site search. The search runs on PostgreSQL
over the models of guides, prompts, tools, practical examples and the glossary, and
each result belongs to one of these types. A page without a row in the
database needs a result type of its own (adapter, filter, label, ranking and
excerpt) that works on texts from templates. That is a task of its own:

> Search: include pages that are not in the database. An adapter that indexes
> the chapters of the topic page as results, with the chapter as title and the
> anchor as address; a new result type "Topic" with label and filter; tests
> for ranking beside the existing types.

Until then footer, home page and the links from search engines lead here.

## Performance

Measured on 2026-12-28 with Chromium against the local server, text compressed
with gzip as in production. "Phone" is 390 pixels wide at three times the
density, with 1.6 Mbit/s, 150 ms latency and a processor slowed down four
times; "desktop" is 1440 pixels wide without a limit.

| Page | Loaded at first | After reading to the end | Largest element visible (LCP) | Layout shift (CLS) |
|---|---|---|---|---|
| German, phone | 814 KB | 1221 KB | 1.1 s | 0.000 |
| German, desktop | 786 KB | 1050 KB | 0.2 s | 0.002 |
| English, phone | 614 KB | 1218 KB | 1.0 s | 0.000 |
| English, desktop | 783 KB | 1048 KB | 0.2 s | 0.000 |
| Home page for comparison, phone | 574 KB | 617 KB | 2.2 s | 0.000 |

About 700 KB of that are the scripts, fonts and styles that every page loads.
The page itself adds 65 KB of HTML and its pictures, which load only when they
come near the screen. For all other pages the stylesheet grows by 2.5 KB
compressed. No new script, no new package, and no database query for the
content; only the links to glossary and guides are looked up.

Measured on 28 December 2026. Added since then: four pictures and four
portraits that load only when needed, and the drawing of a protein (4 KB
compressed).

## Tools used

Written with Claude Code (Claude Opus 5.6) in December 2026. No additional
design or research skill was used; `DESIGN.md`, `PRODUCT.md` and the existing
components set the frame. Research used web search, the Crossref and arXiv
records and the pages of the sources; checks in the browser ran on Playwright
and axe-core. All texts were written for this page.
