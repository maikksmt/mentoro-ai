# The AI glossary

A place to look things up: `/de/glossary/` and `/en/glossary/`. Each term has a
short definition, usually an explanation, and a topic. Terms are written in the
Studio (`studio:glossary`) and are public as soon as they are saved.

| Part | Where |
|---|---|
| Pages | `glossary/views.py`, `templates/glossary/` |
| Which terms a page lists, its filters and addresses | `glossary/browse.py` |
| Names, alphabet, topics | `glossary/names.py` |
| Which terms answer a query, and in which order | `search/glossary.py` |
| Rich text, and texts from before the editor | `glossary/explanation.py` |
| Related terms, pages, chapters | `glossary/related.py` |
| Form | `GlossaryForm` in `studio/forms/reference.py`, `templates/studio/reference/glossary_form.html` |

## The list

A compact list grouped by letter instead of cards. A definition has 80 characters
at most: in two columns, term and definition, about twenty terms fit on a screen, and the
eye runs down the first column. On phones the definition stands below the term.
The whole row is the link. A page has 50 terms.

**Sorting** happens in Python. The order of the database depends on how the
server was set up; with the collation of production, "Überwachtes Lernen" stood
behind "Z" and could not be reached through "U". Umlauts count as their base
letter, digits and signs share the entry "0-9", which only appears if needed.

**Topics** come from the field that is stored. Two spellings of one topic
("10. Trends & Konzepte", "Trends & Konzepte") are one entry of the filter; the
stored values are not changed.

**How filters combine.** Search and topic say what somebody is looking for, the
letter narrows that down. A letter therefore keeps search and topic, a new search
or topic starts without a letter. Letters without a result are no links. The
number of terms and "Show all terms" stand above the list. Every state is an
address: it can be shared, reloaded and reached with "back", and a term's
"Back to Glossary" leads to the list as it was.

## The search

`find_terms()` serves the glossary page and the block of three terms in the
global search. It uses the same full-text search as everything else
(`search/fts.py`, `search/ranking.py`), so there is one set of rules:

1. the term is what was typed, or one of its names ("LLM" for "Large Language
   Model (LLM)")
2. it begins with it
3. it contains it
4. a definition contains it, the short one before the explanation

Case, umlauts and "ue" for "ü" make no difference; words can be typed apart or
together. The glossary page also searches topics and accepts two letters. If
nothing matches, it tries another spelling, then any of the words, and says so. HTML
is never searched: "strong" used to find nearly every term.

**While typing.** The form is an ordinary one. htmx sends it 250 ms after the
last key to the same address, and `HX-Request` gets only the part that changes.
`hx-sync="this:replace"` cancels a request that is still running, so an old
answer cannot replace a new one. There is one list; the former second list with
rules of its own (`/glossary/autocomplete/`) is gone.

## The explanation

`long_definition` uses the Studio's `RichTextWidget` in its full size, with
blueprints, and the rules for texts without a review (`clean_public_richtext`):
no examples from a blueprint, no new image without a description, an empty editor
is stored as empty. Visitors, the version history and people who may only look
get the text through `render_content`, the sanitizer of `core/richtext/`. What the
editor filters in the browser is comfort, not protection. The short definition stays
plain text.

**Older texts.** Most explanations are a sentence without a paragraph followed by
a list. `linebreaks` put one paragraph around everything, which is no valid HTML.
`with_paragraphs()` gives loose text its paragraphs and leaves complete HTML
alone; page, editor and version comparison all use it. If somebody opens such a term
and changes something else, the explanation is stored exactly as it was
(`same_content`). No migration is needed.

The editor writes "ü" as `&uuml;`, which the full-text search takes for a word
boundary. The form stores the letter.

## Related terms and pages

Every suggestion has a reason a reader can check:

- a term whose name the explanation uses; words used in more than a tenth of all
  explanations ("Modell") do not count
- a term whose explanation uses this one, the same topic first
- a published guide, prompt or practical example with the term in its title, then one whose text
  links to the term (`core/connections.py`)
- a chapter of the history of AI that names the term

Without a reason nothing is shown; the same topic alone is none.

## Languages

German and English terms are separate rows, linked by `translation_group`.
`hreflang` only names linked terms. The language switch also leads to an unlinked
term with the same address, and the Studio points such a pair out.

## Performance

Measured with Django's test client, time on the server:

| Terms per language | List | Search | Term |
|---|---|---|---|
| 142 (December 2026) | 18 ms | 20–50 ms | 34 ms |
| 1,000 | 28 ms | 130–350 ms | 70 ms |
| 5,000 | 80 ms | 0.8–2.1 s | 340 ms |

The number of queries does not depend on the number of terms: two for a list, at
most five for a search, twelve for a term. An update while typing is 2 to 15 KB
instead of about 40. The search vector is calculated for each query, which is
what the global search does as well. **From about 1,500 terms per language** it
should become a stored column with a GIN index; before that an index would cost
a migration and bring nothing anybody could notice.

## Tests

`glossary/tests/`, `ExplanationTests` in `studio/tests/test_reference.py`,
`e2e/glossary.js`.

## Ideas for later

- Link the terms that exist in both languages but are not connected; the Studio
  names the candidates with the same address.
- Unite the two spellings of the topic "Trends & Konzepte" and drop the numbers.
- Links from guides to terms, set by authors.
