---
name: mentoro-editorial
description: Schreibt und überarbeitet redaktionelle Inhalte für MentoroAI auf Deutsch und Englisch - Leitfäden, Praxisbeispiele, Prompt-Vorlagen, Glossarbegriffe und Beschreibungen von KI-Tools - mit allen Feldern und Zuordnungen. Nutzen, wenn ein solcher Text entworfen, übersetzt, gekürzt, aktualisiert oder nach einem Prüfbericht korrigiert werden soll, auch wenn nur "schreib was zu …", "mach daraus ein Praxisbeispiel" oder "brauchen wir auf Englisch" gesagt wird. Not for interface texts, emails, code comments, project documentation or for saving anything in the Studio.
---

# Writing for MentoroAI

The result is a complete draft in German and English in one file, ready for an independent review. Nothing is saved in the Studio here.

## Before you write

1. **Research.** Use `research.md` of the piece. If there is none, or it does not cover a fact you need, use the skill `mentoro-research` for exactly that gap. If the site already answers the question, do not write a second page: revise the existing one, and ask in your reply whether the revision should replace it or which different purpose a new page should have.
2. **Kind of content.** Read the reference for it, and only that one:

| Kind | Task | Reference |
|---|---|---|
| Guide | teach knowledge and an approach | [guides.md](references/guides.md) |
| Practical example | show one task from the start to a checked result | [practical-examples.md](references/practical-examples.md) |
| Prompt template | text to copy and reuse | [prompt-templates.md](references/prompt-templates.md) |
| Glossary term | what a word means | [glossary.md](references/glossary.md) |
| AI tool | what a product does and for whom | [ai-tools.md](references/ai-tools.md) |

3. **Format.** [handover.md](references/handover.md) describes `draft.md`: fields, formatting, checks.
4. **Neighbours.** For the tone, read one published piece of the same kind. When revising, start from what is published, keep the address, and change only what the order and the facts require. Tell the person every rule or condition you changed, also small ones ("in fünf Sätzen" to "in höchstens fünf Sätzen").

## How MentoroAI sounds

- German says "du", friendly and precise. English is written from the meaning, not from the German sentences, while facts, figures, examples and recommendations stay the same. Read [english.md](references/english.md) before you write the English of any piece.
- Readers are new to AI. Explain a technical word when it first appears, or link to the glossary term. One word per thing, the one the glossary uses.
- The first sentence answers the question or says what comes out. No warm-up about how fast AI is changing.
- Short sentences, active verbs, concrete nouns. Say each thing once. A sentence that carries more than two facts becomes two sentences or a list.
- No advertising: no superlatives, no "revolutionär", "mühelos", "garantiert", no promised savings of time or money.

## What is true

Readers act on these texts, and MentoroAI promises them that it does not invent anything.

- Every statement about a product, figure or law comes from the research and links to the source where it matters. Things that change get their date ("Stand Dezember 2026"). Keep the provider's qualifiers ("usually", "up to"). Open every outside link you set, also the part after `#`.
- No invented sources, tests, users, quotes, experiences or measurements. If you did not run something, its result is "beispielhaft" / "illustrative". Say that a situation is invented if it could be taken for a report.
- What the research calls open stays out, or is named as open, in the right strength: "Uns ist kein Beleg bekannt" is what you know, "das ist nicht belegt" claims more.
- Where two sources of the provider disagree (company name, limit, plan), do not pick one silently. Write what is true either way and mention it in your reply.
- Calculate every example yourself and check it in both languages.

## In our own words

Nothing on MentoroAI may be a copy, also not of Wikipedia or a provider, and also not when the source is linked. The usual way it happens: the fact is right, the source is named, and its sentence came along.

- Note the fact, close the source, write the sentence. Do not write with the source open beside you and do not swap words in its sentence. The same goes for the order of its points, its examples and its comparisons.
- A sentence translated closely from an English source is a copy too.
- Where the exact wording matters, quote it: short, in quotation marks, with the name and the link. A link alone does not replace the quotation marks.
- Names, titles, commands, menu items and lists of facts may be the same.

## Assignments

Use names exactly as the site has them. Categories, tags and topics: existing ones only; a missing one is a suggestion in your reply, not in the draft. Tools: only those the text really uses. Link inside the text where the other page helps at that point, in the language of the text. Only link pages that are online: open each address once. The site is `https://www.mentoro-ai.com`, unless the order names another address. The rules are in [INFORMATION_ARCHITECTURE.md](../../../docs/INFORMATION_ARCHITECTURE.md).

Search results take their title from the title and their description from the beginning of the introduction; there are no separate fields. Write both so that they stand alone.

## Finish

1. Read the draft once as the reader, once German beside English for the meaning, and once **only the English**, as described in english.md. The last pass is where translated sentences show; it is not done until you changed or deliberately kept each sentence that sounded odd.
2. Run `python3 .claude/skills/mentoro-editorial/scripts/draft.py check <draft.md>`. Correct errors. Look at each hint and decide; hints can be wrong.
3. Run `python3 .claude/skills/mentoro-review/scripts/originality.py <draft.md>`. It compares both languages with the sources you linked. Read each passage it shows; from about eight equal words in a row or the same sentence structure, write it again or mark it as a quote.
4. Reply in German, short, in the words of an editor instead of file formats and script names: what was written and where it is, titles, assignments, what is illustrative, what is open, and each decision as a question with your suggestion. Say that the independent review comes next. Do not call your own draft reviewed.

When a review comes back with `NEEDS_REVISION`, correct what it names, look for the same mistake elsewhere, and leave the rest alone. Where you disagree, say why instead of changing it silently. Every change needs a new review.
