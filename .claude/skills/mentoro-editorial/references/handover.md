# Files that pass between the skills

One folder per piece, named like the German address: `.editorial/<slug>/` in the repository (ignored by git), or a folder the order names. In a claude.ai project use the shared project folder, so that other threads find it.

| File | Written by | Read by |
|---|---|---|
| `research.md` | mentoro-research | editorial, review |
| `draft.md` | mentoro-editorial | review, studio |
| `review.md` | mentoro-review | editorial, studio |
| `studio.md` | mentoro-studio | whoever continues |

Each step reads the files before it instead of searching again. The review names the fingerprint of the draft it read; if the draft changes, the review no longer counts.

## draft.md

```
---
type: example                     guide | example | prompt | term | tool
record: new                       or the number in the Studio; terms: German/English, e.g. 120/121,
                                  or 120 alone if only the English entry is missing;
                                  unknown: an existing entry whose number you cannot see. Has to be filled in before the review
categories: Finanzen; Haushalt & Alltag       German names, separated by ;
tools: ChatGPT; Claude            names as in the catalogue, separated by ;
tags: Recherche, Faktencheck      prompts only, separated by ,
sources_checked: 2026-12-29
---
@@ de
title: …
slug: …

@@ de intro
…

@@ de body
…

@@ en
…
```

| Type | Fields after `@@ de` | Text blocks |
|---|---|---|
| guide | title, slug | intro, body (optional opening), any number of `section: Titel` |
| example | title, slug, persona (optional) | intro, body, outro (optional) |
| prompt | title, slug | intro, body (the prompt), outro (how to use it) |
| term | title, slug, topic, short | body (explanation) |
| tool | title (name) | intro (short description), body (full description) |

Further settings: guide `starter: yes` or `no` only by order. Tool `slug`, `vendor`, `website`, `pricing_model` (`free`, `subscription`, `payg`, `license`, `opensource`, `custom`, `other`), `free_tier: yes|no`, `prompt_input: yes|some|no` (takes prompts), `languages: de, en`. Leave out a setting that should stay as it is.

Slugs: lowercase ASCII, words with hyphens, ä as ae, different in German and English, four to seven words. An address that is online never changes.

## Formatting inside the blocks

Paragraphs, `##` to `####`, `-` and `1.` lists (indented for a second level), tables with a header row, fenced code, `**bold**`, `*italic*`, `` `code` ``, `[links](/de/…)`. Outside links open in a new tab by themselves. Boxes with the layout of the Studio, used sparingly:

```
:::tip Titel
Ein oder zwei Sätze.
:::
```

Kinds: `note`, `tip`, `warning`, `example`, `takeaway`. No HTML, no images: those are added in the Studio by a person.
