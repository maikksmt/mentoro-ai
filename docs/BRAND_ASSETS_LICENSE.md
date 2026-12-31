# Licences of the brand and the graphics

**Status: final draft of 31 December 2026, waiting for the owner's approval.** The owner has decided which
licence applies to what. No lawyer has reviewed the wording. It says nothing about whether a trademark or
copyright exists, and no professional trademark check of name and logo has taken place.

MentoroAI is free software. Its name, its logo and the graphics that identify it are not part of
what the software licence gives away. Illustrations that help people learn may be used elsewhere.

## Which licence applies to what

| What | Where | Licence |
|---|---|---|
| **Software**: code, templates, stylesheets, generators, tests, documentation | everything not named below | GPL-3.0-or-later, [`LICENSE.txt`](../LICENSE.txt) |
| **Logo, seal and wordmark** | `static/marke/`, `static/img/favicon.ico`, `static/img/apple-touch-icon-*.png`, `static/img/logo-512.png` | brand asset, see below |
| **Area icons** | the drawings in `templates/marke/` | brand asset, see below |
| **Preview pictures for shared links** | `static/img/og-de.png`, `static/img/og-en.png`; layout and lettering of `static/img/ai-history/og-*.jpg` | brand asset, see below; the photo in the last two is in the public domain (NASA) |
| **Templates and pictures for social media and video** | not in this repository | separate brand assets, not released for free use |
| **Own editorial illustrations** | `static/img/example.svg`, `static/img/ai-history/noise-*.webp`, the drawings in `templates/content/ai_history/graphics/` | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), see below |
| **Heroicons** | through the package `heroicons`; the magnifying glass in `templates/base.html` | MIT, Tailwind Labs |
| **Sun and moon** | in `templates/base.html` | MIT, from the examples of daisyUI |
| **Fonts** | `static/fonts/` | SIL Open Font License 1.1, `OFL.txt` in each folder, origin in [`static/fonts/README.md`](../static/fonts/README.md) |
| **Historical photos and portraits** | `static/img/ai-history/` | as listed in [`AI_HISTORY_ASSETS.md`](AI_HISTORY_ASSETS.md) |
| **Signs of Google and GitHub** | `static/img/github-mark*`, the buttons for signing in in `templates/account/` and `templates/socialaccount/` | trademarks of their owners, used only to name them |
| **Logos of AI tools** | uploaded, not in this repository | trademarks of their owners, used only to name them |
| **Other people's software** | `static/tinymce/`, `static/js/klaro/`, `static/js/htmx.min.js` and others | their own licences, in or beside the files |

## Brand assets

Copyright (C) 2026 Maik Kusmat, as far as copyright exists. All rights reserved.

The brand assets are **not** licensed under the GPL. They lie in files of their own, which hold nothing else,
and the software runs without them once they are exchanged. No permission is given to use them as the sign
of another website, product or organisation, or to change them. In terms of section 7 (e) of the GPL
version 3, no rights are granted under trademark law for the name "MentoroAI" and the logo.

**Allowed without asking:**

- to keep the files in copies and forks of this repository, and to run them locally for development
  and testing
- to name MentoroAI, to link to it and to show the unchanged logo while reporting about it, as long
  as nobody is led to believe that MentoroAI is behind it or supports it
- everything the law allows anyway

**Whoever publishes a website of their own from this code** replaces the name and the brand assets.
What has to be exchanged:

1. `static/marke/`, `static/img/favicon.ico`, `apple-touch-icon-*.png`, `logo-512.png`
2. `static/img/og-de.png`, `og-en.png`, `static/img/ai-history/og-*.jpg`
3. the five drawings in `templates/marke/`
4. the name "MentoroAI" in templates, e-mails, translations and settings

Other uses: contact@mentoro-ai.com.

## Own editorial illustrations

They may be shared and adapted, also commercially, with credit:

> Illustration: MentoroAI (https://www.mentoro-ai.com), CC BY 4.0

If you change something, say so. The drawing of the protein uses measured data that are free of
rights (PDB 6Y4F, CC0). A new illustration carries this licence only if it is listed in the table
above.

## Origin

The logo, the area icons, the preview pictures and the place holder were written as SVG, HTML and CSS
in December 2026 by Claude Code (Claude Opus 5.6) on behalf of Maik Kusmat, who chose, corrected and
accepted them. No image generator, stock material or templates of others were involved. The older
diagrams of the history of AI were made in the same way. Whether, and how far, copyright exists in
works made with the help of AI depends on the human part and is open in the individual case. No
exclusive rights are therefore claimed that do not exist.

The lettering in the logo and the pictures is set in Lexend and Source Sans 3 (OFL 1.1), which allows
this without conditions for the picture.

The fonts themselves are the complete files of their authors: Source Sans 3 as published by Adobe,
Lexend as published by Google Fonts, JetBrains Mono as published by JetBrains, the last one also in
reduced versions, which its licence allows. Sources, checksums and the reasons are in [`static/fonts/README.md`](../static/fonts/README.md).

## What was published before

Licences already given stay valid. Files that were in this repository under the GPL before, among
them the former logo, the former preview pictures and the diagrams of the history of AI, can still
be used under it in those versions. For the diagrams CC BY 4.0 is an additional choice.

## Open legal questions

To be answered by a specialist before or soon after the first publication:

1. Is the exception for the brand assets worded clearly enough beside the GPL? The files are separate, but
   the pages show both together.
2. Which protection exists for works made with the help of AI?
3. Trademark check of the name "MentoroAI" and the logo.
