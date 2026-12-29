# Information architecture

How content is classified and connected, for authors and developers. The rule
behind all of it: **as simple as possible, as extensive as necessary.** A field
stays if somebody uses it: a reader, the search, a suggestion or a technical
process. A connection is written down once and used in both directions.

Audited in December 2026 on the live content: 94 tools, 14 guides, 10 practical
examples, 12 prompt templates and 191 glossary terms per language.

## The model

```mermaid
flowchart LR
    Category["Category<br/>(translated)"]
    Tag["Tag"]
    Topic["Glossary topic<br/>(text per language)"]
    Tool["AI tool"]
    Guide["Guide"]
    Case["Practical example"]
    Prompt["Prompt template"]
    Term["Glossary term"]

    Tool -- "1 to 3" --> Category
    Guide -- "1 or 2" --> Category
    Prompt -- "2 or 3" --> Tag
    Term -- "exactly 1" --> Topic
    Guide -- "assigned" --> Tool
    Case -- "1 or 2" --> Category
    Case -- "assigned" --> Tool
    Prompt -- "assigned, only if made for it" --> Tool
    Guide -. "link in the text or card" .-> Case
    Guide -. "link in the text or card" .-> Prompt
    Case -. "link in the text" .-> Prompt
    Guide -. "link in the text" .-> Term
    Case -. "link in the text" .-> Term
    Term -. "name in the explanation" .-> Term
```

Solid arrows are stored relations. Dotted ones are read from the published
texts by `core/connections.py`; nobody maintains them. The opposite direction
of every arrow is derived.

## Four questions, four mechanisms

| Question | Mechanism | Used by | Read by |
|---|---|---|---|
| What do people use it for? | **Category**, one translated list for tools, guides and practical examples | tools, guides, practical examples | catalogue filter and its indexed pages, topics above the lists of guides and examples, search, similar tools, guides and examples on a category page, similar pages, topic filter of the search |
| What else is it about? | **Tag**, free words | prompt templates | search and its topic filter, similar templates |
| Which part of the subject AI? | **Topic**, a text per language | glossary | topic filter, order of related terms |
| Which tool does it take? | **Tool assignment** | guides, practical examples, templates | tool page, template filter "Tool", search, similar pages |

Categories are the common taxonomy where types share a question: what is the task?
The topics of the glossary (Models & architectures, Ethics) explain a field of
knowledge instead; hardly any pair means the same, so they stay apart. Templates
have tags and no category: twelve entries are read faster than filtered. **Think
again when the list has more than 30 entries**, that is two full pages; then add
`categories` from the existing list, not a new classification.

The lists of guides and practical examples offer their categories as topics
(`catalog/filtering.py`), but only if at least two are in use. Filtered lists are
`noindex`; the page for search engines is the one of the category in the catalogue.

The search offers both in one selection, "Topic": the categories and tags of the results it
found, never a list of its own (`search/facets.py`). The topics of the glossary stay with its
terms and lead to the glossary, filtered by search and topic. The address carries the
choice (`?q=…&type=guide&topic=category-…`), all of it `noindex`.

### Categories

- One to three per tool, one or two per guide or practical example: what people *mainly* use it for,
  not everything it can do. Nearly every tool helps productivity; the category
  belongs to tools whose purpose it is.
- "General chat assistants" is for assistants that answer anything.
- A new one needs at least three tools (`Category.MIN_TOOLS_FOR_SEARCH`), a name
  readers would look for and a German and English name with description. Do not
  name products or vendors.
- Look for an existing one first. The Studio refuses a second one with the same name.
- The address of a category is public and indexed. Rename the name, keep the
  address. Merging two needs a redirect and a decision of the project owner.
- Categories without a public tool are not offered in the catalogue.
- The catalogue shows them as a selection next to the search and as a list of links
  below the tools. The links are how search engines get to the category pages: keep them.

### Tags

- Only for templates, two or three: the situation ("E-mail", "Learning"), not the
  tool and not the word "prompt".
- Use a word that is in use already; the form lists them. "E-Mail" and "e-mail"
  are one tag (`TAGGIT_CASE_INSENSITIVE`).
- Tags are not translated. Readers see them in one place, the topic filter of the search,
  and only those of published templates. A German template with English
  sister gets the words readers of both would type.

### Glossary topics

- Each term has exactly one. Choose from the list of the form. A new topic is
  worth it from about ten terms and is needed in both languages.
- A term in a missing language opens with the topic of that language.

## The fields

### AI tools (public as soon as they are saved)

| Field | Meaning | Where readers meet it |
|---|---|---|
| Name, provider, website, logo | as the provider writes them | everywhere |
| Short description | one or two sentences: what for | cards, search, top of the page |
| Categories | see above | filter, page, search, similar tools |
| Pricing model | how the paid version is charged; "Completely free" if there is none | card, page |
| Can be used for free | free plan or basic version, no mere trial. Implied by "Completely free" | card, page, filter |
| Takes prompts (`prompt_input`) | can people tell the tool in their own words what to do: yes, only in some functions, no. **Empty means not classified yet** and changes nothing for readers. See below | page |
| Supported languages | languages of the user interface according to the provider. **Empty means unknown**, not "none" | card (three, the reader's own first), page |
| Visible from (`published_at`) | a future date hides the tool everywhere until then | not shown |
| Show on the homepage (`is_featured`) | the homepage shows the six chosen ones that changed last | homepage |
| Web address | never change it once public | address |
| Pricing plans, affiliate programmes | internal | nowhere |

"Freemium" can no longer be chosen: "Subscription" plus "Can be used for free" says
the same. Tools that still have it keep it.

**Takes prompts** cannot be derived. A tool without a template may only wait for one,
an assignment can be wrong, and a category says what a tool is for, not how it is used.
So somebody decides, with a page of the provider as proof:

- *Yes:* free instructions are how the tool is used, also special ones for images, music or code.
- *Only in some functions:* a chat, an assistant or one function takes them. The description names it.
- *No:* buttons and settings, or a text that is only processed: translated, corrected, read
  aloud. For readers a text field like that is the same as none, so it has no value of its own.

"No" counts at once, also for templates published before: the tool page offers no prompt
and no templates, the template does not name the tool, the filter of the templates and the
Prompt Studio do not offer it. The published assignment itself is not changed. In the
Studio the tool can no longer be chosen for a template; an existing assignment stays until
somebody removes it, and the editor names it. Guides and practical examples can use every
tool: they are the place for tools without prompts. There is no filter and no category for it.

**No longer edited:** the numeric *rating* had no criteria, no author and no date,
and could be taken for a user review. *Tags* of tools were read by nothing. The
columns, their values and the version history are still there; removing them is a
separate decision, see below.

### Guides

Categories, AI tools the guide really explains, starter guide (exactly one published
guide; first in the list, linked on the homepage). No audience and no level: the
introduction says for whom a guide is, and with 14 guides nobody filters by it.

### Prompt templates

AI tools **only if the template was written or tested for them**, and never one that takes no prompts. A template that
works anywhere has none, and is found under "all tools". Tags see above.

### Practical examples (`usecases`)

Called "Praxisbeispiele" and "Practical Examples" since December 2026. The app, the
tables and the addresses `/de/usecases/` and `/en/usecases/` keep their name: renaming
them would cost redirects and migrations and help no reader. How to write one:
[PRACTICAL_EXAMPLES.md](PRACTICAL_EXAMPLES.md).

- **Categories:** what the task is about, one or two.
- **AI tools** used in the example.
- **Audience** (`persona`), optional free text: only if the example suits one group in
  particular ("Teachers"). No names, no ages. It is shown on the card and searched,
  but does not decide what is similar.

### Glossary terms

Term, topic, short definition, explanation, language, linked translation; see
[GLOSSARY.md](GLOSSARY.md).

## Connections

### What authors do

- **Link in the text** where the other page helps at that point. That is enough:
  the page behind the link shows yours too, under "Goes well with this" or with the
  tool.
- **Assign a tool** if the page works with it. Never assign the page at the tool;
  there is no field for it on purpose.
- Link in the language of the text (`/de/...` from German texts).
- Do not add links only so that something appears somewhere.

### What readers see

| Page | Section | Comes from |
|---|---|---|
| Guide | Suitable AI tools | assigned tools, categories with tools |
| Guide, practical example, template | Goes well with this | pages of the *other* types that link here or are linked here, at most three |
| Guide, practical example, template | Related guides / similar ... | same type; see the rules below, at most three |
| Tool | Suitable prompts | templates with the tool |
| Tool | Guides and practical examples with this tool | assigned first, then linked in the text; specific ones first; three each |
| Tool | Similar tools | shared categories, the rarer the category the more it counts |
| Category in the catalogue | Guides and practical examples on this topic | both, if they are in the category |
| Term | pages, terms, chapters | [GLOSSARY.md](GLOSSARY.md) |

### The rules

`core/connections.py` for pages, `catalog/related.py` for tools:

1. Only published content of the same language, read from the snapshots
   (`live_i18n`, `live_structure`). A draft changes nothing before its publication.
2. A reason is needed. Two pages of a type are similar if one links to the other, if
   they share an assigned tool, category or tag, or if they mention two of the same
   tools or terms.
3. What everybody has in common is no reason: a tool or term on more than 15 % of
   all pages (at least 5) or on a quarter of the pages of one type (at least 3).
4. A page that links to more than a quarter of all pages (at least 5) is a directory.
   Its links do not make it similar to everything.
5. **No reason, no suggestion.** The section is left out. It is never filled up with
   the newest pages.
6. Cards that a guide already shows are not repeated below it.

Every page view reads the connections anew with a fixed number of queries (about
11, whatever the number of pages; 15 ms for the content of December 2026). There is
no cache to go stale. If the site grows past some hundred pages, measure again.

## Languages

| | Rule |
|---|---|
| Category | one row, name, address and description per language. Both are needed |
| Tag | one word for all languages |
| Topic | a text on each term; the pairs follow from linked terms |
| Tool | one row, texts per language. The catalogue also shows tools without a translation, the search of the website does not |
| Guide, practical example, template | one row, texts and publication per language, relations for all languages |
| Suggestions | only within one language |

## Publication

Unchanged: guides, templates and practical examples go through draft, review and release, and
their relations, categories included, are part of what is released. Tools, terms, categories and tags have
no workflow, are public when saved and keep a version history (tags have none). Do
not add states to them.

## Commands

| Command | What it does |
|---|---|
| `content_structure_report` | counts how categories, tags, topics, fields and links are really used. Runs in a read-only transaction and prints no drafts and no personal data |
| `trim_tool_categories` | dry run of the reviewed clean-up in `catalog/category_trim.csv` |
| `trim_tool_categories --apply` | takes the tools out of the listed categories; adds, renames and deletes nothing |
| `trim_tool_categories --undo --apply` | puts them back |
| `classify_tool_prompts` | dry run of the first classification in `catalog/prompt_input.csv`: which tools take prompts, and what that rests on |
| `classify_tool_prompts --apply` | writes it for tools nobody has classified yet. Never overwrites a decision from the Studio; can be repeated |

Before `--apply`: back up the database, run the dry run, read the last lines (they
name each category whose page would leave the search engines; in December 2026 only
"E-commerce & retail", which keeps two tools that really belong there).
Each changed tool gets versions in its history. The dates of the tools do not change.

## Decisions

| Decision | Why | Instead of |
|---|---|---|
| Keep separate mechanisms, connect the types through links | the texts link to each other already; reading the links gave accurate suggestions at no cost for authors | one taxonomy for everything: 230 pages to classify, no question it would answer today |
| Practical examples use the categories of the tools | nothing new to maintain; snapshots, review and version history already know them; one filter works for examples and guides | a list of target groups: with ten examples nearly one group per example, and "private person" says less than "Everyday life" |
| Audience stays, optional and as free text | it helps the search ("teachers") where it applies | a required field that authors fill with invented people; removing it with the published values |
| Practical examples keep their place in the navigation | five entries fit; a common menu "Knowledge" would add a step to each of them | grouping guides, examples and glossary |
| Categories of the catalogue as a selection | 31 buttons stood before the first tool | grouping categories, which would be a second level to maintain |
| Derive the opposite direction | nothing to keep in step | fields on both sides |
| Leave a section out rather than fill it | before, 13 of 14 guides suggested the same newest three | filling with new pages |
| Weigh categories by how rare they are | before, one tool was "similar" on 92 of 94 pages | the most recently changed tool with any shared category |
| Hide the rating | no method, no source, no date | inventing a rating system |
| Keep the columns of rating and tool tags | removing data cannot be undone and needs the owner's decision | dropping them in a migration |
| A field for "takes prompts", with an empty state | templates were suggested for tools that only have buttons; nothing stored tells them apart | deriving it from assignments or categories; a taxonomy of input types |
| No new fields for level, language of input and output | more work for authors, no reader task that needs them | |

### Migration `usecases.0009`

Adds the relation to the categories, makes the audience optional and notes in every
published snapshot that no category was published. Without that note the first
category in a draft would be public at once. It changes no text, date or address.
An example that is *waiting for review* during the update has to be submitted again,
because categories are now part of what the review confirms.

Open: whether `Tool.rating` and the tags of tools are dropped for good, and whether
the clean-up of the categories is applied.
