# Licences of the brand and the graphics

**Status: approved by the owner, Maik Kusmat, on 1 January 2027.** No lawyer has reviewed the wording. It says
nothing about whether a trademark or copyright exists, and no professional trademark check of name and logo
has taken place.

- **The software is free.** You may run, study, change, pass on and sell it under the GPL. Changes that
  you keep private need not be published. Nothing in this document takes away from that.
- **The logo and the other brand assets are not under the GPL.** Projects of your own use signs of their own.
- **Own illustrations** may be used elsewhere with credit, under CC BY 4.0.
- **What others have made** keeps the licence its creators gave it.

## Which licence applies to what

Only what is named here is an exception. Every other file belongs to the software.

| What | Where | Licence |
|---|---|---|
| **Software**: code, templates, stylesheets with their colours and measures, generators, tests, documentation | everything not named below | GPL-3.0-or-later, [`LICENSE.txt`](../LICENSE.txt) |
| **Logo, seal and wordmark** | `static/marke/`, `static/img/favicon.ico`, `static/img/apple-touch-icon-*.png`, `static/img/logo-512.png` | brand asset |
| **Area icons** | the five drawings in `templates/marke/` | brand asset |
| **Preview pictures for shared links** | `static/img/og-de.png`, `static/img/og-en.png`; layout and lettering of `static/img/ai-history/og-*.jpg` | brand asset; the photo in the last two is in the public domain (NASA) |
| **Templates and pictures for social media and video** | not in this repository | brand assets, not released for free use |
| **Own editorial illustrations** | `static/img/example.svg`, `static/img/ai-history/noise-*.webp` | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| **Diagrams of the history of AI** | `templates/content/ai_history/graphics/` | the illustration under CC BY 4.0, or the file under the GPL: your choice |
| **Historical photos and portraits** | `static/img/ai-history/` | one line for each in [`AI_HISTORY_ASSETS.md`](AI_HISTORY_ASSETS.md) |
| **Fonts** | `static/fonts/` | SIL Open Font License 1.1, `OFL.txt` in each folder |
| **Icons and software by others** | among them the magnifying glass, sun and moon in `templates/base.html` | [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) |
| **Signs of Google and GitHub** | `static/img/github-mark*`, the buttons for signing in in `templates/account/` and `templates/socialaccount/` | trademarks of their owners, used only to name them |
| **Logos of AI tools** | uploaded, not in this repository | trademarks of their owners, used only to name them |

## The GPL stays whole

**This document adds no restriction to the rights that the GPL gives you in the software.** Section 10 of the
GPL version 3 would not allow one. Should a sentence here seem to restrict them, the GPL counts for the
software, and that sentence does not.

**The brand assets are separate works beside the software.** Each is a file of its own that holds a picture
and no program. The code contains none of these drawings, it only names the place where the file lies. It
shows whatever picture lies there, and it runs with other pictures. The repository brings both together
as an aggregate in the sense of section 5: the terms of the brand assets do not reach the software, and the
GPL does not reach the brand assets.

**What shows a brand asset is software.** The template that includes an icon and the rule for its size are under
the GPL. So are the colours, the measures and the layout of the site.

**Two terms of section 7 apply, and no others:**

- 7 (c): the origin of the material must not be misrepresented. Changed versions are marked as changed.
- 7 (e): no rights under trademark law are granted for the name "MentoroAI" and the logo, as far as such
  rights exist.

They apply to what Maik Kusmat has added to the source files that bring name, logo, icons and preview pictures
into pages, e-mails and metadata. Section 7 asks for a notice in the files themselves. Each of these has one:

- `templates/base.html`, `templates/studio/base.html`, `templates/offline.html`
- `templates/emails/base.html`, `templates/emails/base.txt`
- `templates/partials/_kind_icon.html`, `assets/css/input.css`
- `core/seo/schema.py`, `core/seo/utils.py`, `content/views/ai_history.py`, `mentoroai/urls.py`

A file of the software without this notice is under the GPL without additional terms.

## Brand assets

Copyright (C) 2026 Maik Kusmat, as far as copyright exists. All rights reserved, except for what follows.

**Allowed without asking:**

- to keep the files unchanged in copies and forks of this repository, to pass them on with it, and to run
  them locally for development and testing
- to show the logo when you write or speak about MentoroAI, teach about it, link to it or name it as a source.
  Size and file format may change, nothing else
- everything the law allows anyway

Anything else needs permission: contact@mentoro-ai.com.

## Forks and projects of your own

**Nobody should take your project for MentoroAI, for a part of it or for something it supports.** So give a
website, product or organisation of your own its own name and its own signs.

**You may always say what is true:**

- where your project comes from, for example "based on MentoroAI" or "a fork of MentoroAI", as long as that is
  not its name
- the name MentoroAI in documentation, articles, lessons, comparisons, research and criticism
- credits, sources, copyright and licence notices. **Keep these when you rename the rest:** the GPL and CC BY
  ask for them
- the name in code, folders, file names and addresses, such as the package `mentoroai/`

The law may allow more. This document does not restrict that.

**A list that helps before you publish a website of your own.** It is about name and signs, not a condition
for the code:

1. exchange `static/marke/`, `static/img/favicon.ico`, `apple-touch-icon-*.png` and `logo-512.png`
2. exchange `static/img/og-de.png`, `og-en.png` and `static/img/ai-history/og-*.jpg`
3. exchange the five drawings in `templates/marke/`
4. put your own name where MentoroAI stands for the operator: titles, header, footer, e-mails, legal pages and
   the data for search engines

## Own editorial illustrations

They may be shared and changed, also commercially. The licence is given by Maik Kusmat. Credit:

> Illustration: [MentoroAI](https://www.mentoro-ai.com), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

If you change something, say so, for example "colours changed". The credit must not sound as if MentoroAI
supported you.

**CC BY 4.0 applies only as far as there are rights that can be given.** It does not cover:

- **material of others** in or beside an illustration
- **works in the public domain**, which everybody may use anyway
- **facts and figures.** `protein.html` draws measured data that are free of rights (PDB 6Y4F, CC0).
  `jagged.html` draws figures reported by the AI Index 2026 of Stanford University; the report itself has a
  licence of its own
- **parts without copyright,** for example because a person's creative contribution is missing. Nobody needs a
  licence for those, and none is claimed. A credit is welcome there, not a duty
- the name and the logo

A new illustration carries this licence only if the table above names it.

## Material of others

This document grants nothing for it and takes nothing away.

- **Historical photos.** Creator, source, licence and edits of each are in
  [`AI_HISTORY_ASSETS.md`](AI_HISTORY_ASSETS.md). Credit the creator named there, not MentoroAI.
- **Public domain.** MentoroAI claims no rights in its cropped and scaled copies. A work that is free in the
  United States may be protected elsewhere.
- **CC BY-SA.** The edited copies here stay under the licence of the original, and so does what you make from them.
- **People in photos.** The licence of a photo does not cover the rights of those it shows.
- **NASA.** Its material must not look like a recommendation by NASA.
- **Fonts.** Complete files as published by Adobe, Google Fonts and JetBrains, and reduced files of JetBrains
  Mono, which its licence allows. Origin and checksums: [`static/fonts/README.md`](../static/fonts/README.md).
  What you write or draw with a font is not bound by its licence.
- **WOFF and WOFF2.** For the OFL a new format makes a changed version, which may not use a reserved name. Its
  publisher excepts WOFF and WOFF2 on two conditions: the font data stays unchanged except for the
  compression, and the metadata of the new format is left out or repeats that of the font completely and
  unaltered ([OFL FAQ, 2.2 and 2.2.1](https://openfontlicense.org/ofl-faq/)). `Lexend-VF.woff2` was packed in
  this way, without such metadata. Not every converter works like that (2.2.2).

## If you change something

**What you keep private, you need not publish.** You may change the software and use it privately, also within
an organisation, and never release it
([GPL FAQ](https://www.gnu.org/licenses/gpl-faq.html#GPLRequireSourcePostedPublic)). The duties for the software
begin when you convey it, which means that others can make or receive copies (sections 0 and 2 of the GPL).
Those of CC BY and CC BY-SA begin when you share something with the public.

| You change | When you pass it on |
|---|---|
| the software | say that and when you changed it, keep the notices, license it under the GPL and offer the source (sections 5 and 6) |
| an own illustration or a photo under CC BY | give credit, link to the licence, say what you changed |
| a photo under CC BY-SA | the same, and pass your version on under the same or a compatible licence |
| a work in the public domain | nothing is asked for; a source helps others |
| a font | keep the OFL and do not use its reserved name. Cutting counts as a change, and so does converting, except as described above for WOFF and WOFF2 |
| Heroicons, sun and moon | keep the notice in [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) |
| a brand asset | ask before you change it, except for size and file format |

## Origin

Claude Code (Claude Opus 5.6) wrote the logo, the area icons, the preview pictures and the place holder as SVG,
HTML and CSS in December 2026. Maik Kusmat commissioned, chose, corrected and accepted them. No image
generator, stock material or templates of others were involved. The diagrams of the history of AI were made
in the same way. The noise pictures are calculated, not the output of an AI model.

**Copyright in works made with the help of AI depends on the creative contribution of a person.** German law
protects personal intellectual creations only
([section 2 (2) UrhG](https://www.gesetze-im-internet.de/urhg/__2.html)). The help of an AI does not rule that
out, and it does not replace it. How far it holds must be judged for each work and each of its parts; for the
works named here nobody has examined it. This document therefore claims no exclusive rights that do not exist.

The lettering in the logo and the pictures is set in Lexend and Source Sans 3.

## What was published before

**Rights already given stay.** They cannot be revoked as long as the conditions are met (section 2 of the GPL).
What was given under the GPL in this repository before can still be used under it in those versions, without
the two terms of section 7 above. That includes the former logo, the former preview pictures, the diagrams and
the noise pictures. For the last two, CC BY 4.0 is an additional choice. The notices of others stay as they are.
