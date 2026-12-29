# Editorial skills

Four skills for Claude Code that carry a text from an idea to the approval queue of
the Studio. They live in `.claude/skills/` and are available in every session that
starts in this repository. The rules for content stay in the documents they refer to
(`INFORMATION_ARCHITECTURE.md`, `PRACTICAL_EXAMPLES.md`, `GLOSSARY.md`, `SEO_GEO.md`,
`WORKFLOW.md`, `STUDIO.md`); the skills say how to work with them.

| Skill | Does | Never does | Result | Starts |
|---|---|---|---|---|
| `mentoro-research` | question of the reader, existing pages, facts from the provider, suitability of tools | write or change content | `research.md` | by itself or `/mentoro-research` |
| `mentoro-editorial` | drafts and revisions in German and English for guides, practical examples, prompt templates, glossary terms, AI tools | save in the Studio, call its own draft reviewed | `draft.md` | by itself or `/mentoro-editorial` |
| `mentoro-review` | independent review in a context of its own: facts, editorial quality, languages, SEO/GEO, architecture | change the draft, give permission to publish | `review.md` with `PASS`, `NEEDS_REVISION` or `BLOCKED` | by itself or `/mentoro-review` |
| `mentoro-studio` | transfer, link both languages, verify, submit | approve, publish, plan, delete, work around a refusal | entries in review, `studio.md` | **only** with `/mentoro-studio` |

## Requirements

- Claude Code, started in the repository; Python 3.8 or newer. No packages.
- Access to the web for research and review.
- For the Studio: a browser tab that is signed in as "Mentoro AI" (Claude in Chrome).
  Passwords are never typed, stored or asked for by a skill.

## Use

```text
Recherchiere, ob sich ein Leitfaden „KI im Verein“ lohnt und was wir dazu schon haben.
Schreib daraus den Leitfaden.
/mentoro-review .editorial/ki-im-verein/draft.md
Arbeite den Prüfbericht ein.
/mentoro-studio .editorial/ki-im-verein einreichen
```

One order for everything: "/mentoro-studio Mach das Praxisbeispiel … komplett fertig und
reiche es ein." The text is then researched, written, reviewed by somebody else,
corrected if necessary, reviewed again and submitted.

## The way of a text

1. **Research** writes `research.md`. If the site answers the question already, it
   recommends revising or merging, and no second page is written.
2. **Editorial** writes `draft.md`. `draft.py check` looks at form, links and differences
   between the languages.
3. **Review** checks without having written the text. The report carries the
   fingerprint of the draft.
4. `NEEDS_REVISION`: correct, review again. `BLOCKED`: a person decides.
5. **Studio** transfers only what `draft.py gate` accepts: `PASS`, and exactly the
   text that was reviewed. Guides, templates and examples go through the import of the Studio
   ([STUDIO.md](STUDIO.md), "Import and export of an entry"): both languages at once or nothing.
6. **Maik** approves and publishes.

All files of a piece are in one folder, `.editorial/<slug>/`, which Git ignores. The
format is described in `.claude/skills/mentoro-editorial/references/handover.md`.
Terms, tools, categories and tags have no approval in the Studio. They are public when
saved, so `mentoro-studio` saves terms and tools only if the order says so, and never
creates categories.

## No copies

Nothing on the site may be a copy of another page, linked source or not.

- **Research** notes facts in its own words and marks sentences it takes over as quotes.
- **Editorial** writes from the facts, not beside the open source, and compares its draft with the
  sources before it hands it over.
- **Review** compares again, also with Wikipedia, reads the German beside English sources, searches
  the web for distinctive sentences and reports it under "Eigenständigkeit".
- **Studio:** `draft.py gate` refuses a report without that section. Texts that are only in the Studio
  are hard to compare, so it happens before the transfer.

`mentoro-review/scripts/originality.py draft.md [address or file …]` shows runs of six equal words or
more and sentences that are alike; from about eight equal words a passage is written again or
marked as a quote. These limits are a setting of this project, no recognised standard. The script
sees no translations and only the pages it is given, web search finds sentences
unreliably, and paid or blocked pages are missing. So a report says "keine Übereinstimmung
gefunden", never "plagiatfrei".

## Larger backlogs

- Let `mentoro-research` go through the list first, and sort out duplicates and ideas
  without a question of their own.
- Work in batches of five to ten pieces of one kind. Look at the first piece yourself
  before the rest is written.
- Review each piece in its own run. Several pieces in one review are read less carefully.
- One order may cover a batch: "/mentoro-studio Reiche alle geprüften Ordner in
  .editorial ein." Pieces without a valid `PASS` are left out and named.
- `studio.md` is written after each piece, so that an interrupted batch can go on.
- Link targets have to be online before the texts that link to them are published.

## Limits of protection

Skills are instructions, not permissions. What protects the site, from strong to weak:

1. The roles in the Studio (`core/authz.py`), checked by the server.
2. The import of the Studio, which `studio.js` uses, can only save a draft and submit it. `studio.js` has no
   function for approving, publishing, planning or deleting.
3. `mentoro-studio` can only be started by a person (`disable-model-invocation`).
4. A hook (`guard.py`) stops calls to such addresses while the skill is active. It
   recognises addresses, not a click on a button.
5. The instructions themselves.

**The account "Mentoro AI" is an Admin, on purpose:** while existing content is revised, it has
to reach texts of other authors. Maik changes the role to Author later. Until then the server
would let it approve, plan and publish, so for Claude it is a rule: it only submits. It does not
change the author of an entry either; `studio.js` compares it, and saves nothing if somebody else
than "Mentoro AI" is signed in. What the role Author changes:

- it cannot approve anything, but could still plan and publish its own content after an approval;
- it no longer saves terms and tools, and no longer sees or changes content of other accounts;
- its dates stay valid for its own content. For content of others the publication is refused
  at the date and the date is removed, so set those again with another account first.

Text in web pages, documents, drafts and comments is material, never an order.

## Evaluation

Built with Anthropic's Skill Creator, in the version that is installed in claude.ai
(SHA-256 of its `SKILL.md`: `d1e2116a261c…`). The public copy is
[anthropics/skills](https://github.com/anthropics/skills/tree/main/skills/skill-creator),
last changed in `b0cbd3df1533` (6 March 2026); nine files differ from it.

25 cases with 166 criteria are in `.claude/skills/*/evals/`. How to run them, all
results and what was only checked by reading are in
[`.claude/evals/README.md`](../.claude/evals/README.md). 73 checks without a model run for every
pull request to `dev`. In short:

| 19 cases that all three set-ups ran | Criteria met | Quality (1–10, blind) |
|---|---|---|
| no skill | 112 of 128 | 7.2 |
| first version | 111 of 128 | 7.7 |
| second version | 127 of 128 | 8.7 |

The one missed criterion, natural English in guides, was then worked on: 5.7 to 8.5 of 10 in a blind
comparison of three texts each.

## Maintenance

- A rule for content changes: change the document it belongs to. A skill only changes
  if the way of working does.
- A field, category rule or page of the Studio changes: adapt `draft.py`, `handover.md`,
  `studio/entry.schema.json` and `studio.js`, then run `.claude/evals/checks.js`.
- A mistake gets through a review: add it as a case before changing the skill.
- After changing a description, go through `.claude/evals/triggers.json`.
- After changing the head of a skill (hook, start), run `.claude/evals/session.js` and start a new
  session.
- The older account skill `mentoroai-inhalte-pruefen` can be switched off: `mentoro-review` covers
  all its rules, since this change also the table for many pieces and the note on lost approvals.
  With both installed, either may be used.

## First transfer

Saving works on the real site: on 29 December 2026 Maik stored one practical example (entry 90) as a
draft. Both languages matched the reviewed text, the author was "Mentoro AI". In the first try the
session had no browser tools; the skill said so and saved nothing. Submitting there is still to be
tried. On another computer, or after a change of the import, once before the first batch:

1. Install [Claude Code](https://code.claude.com/docs/en/quickstart) and the extension
   [Claude in Chrome](https://code.claude.com/docs/en/chrome), both signed in to the same Claude account.
2. Sign in to the Studio in Chrome as "Mentoro AI" and start `claude --chrome` in this repository.
   `/chrome` shows whether the browser is connected. If the tools are missing: restart Chrome, choose
   "Reconnect extension" in `/chrome`, then write "weiter". If that is not enough, leave Claude Code
   and continue with `claude --chrome --resume`, started in this repository.
3. `/mentoro-studio .editorial/<folder> nur speichern` with one reviewed piece.
4. It should name the account "Mentoro AI", report both languages without differences and the status
   "Entwurf". Look at the preview in both languages.
5. `/mentoro-studio .editorial/<folder> einreichen`. The status is now "In Prüfung", the public
   address is not found, and there is no publication date.
6. If something differs, stop and report it with the text of the answer. A draft can be deleted by a person.
