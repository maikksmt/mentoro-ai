---
name: MentoroAI
description: One calm, text-first design system for the public website and MentoroAI Studio, in light and dark.
colors:
  primary: "oklch(48% 0.17 241.966)"
  primary-content: "oklch(100% 0 0)"
  primary-dark: "oklch(74% 0.125 241.966)"
  page: "oklch(100% 0 0)"
  page-dark: "oklch(21.5% 0.012 265)"
  surface: "oklch(96.8% 0.004 260)"
  surface-dark: "oklch(26% 0.014 265)"
  line: "oklch(89% 0.009 260)"
  line-dark: "oklch(37% 0.016 265)"
  text: "oklch(22.389% 0.031 278.072)"
  text-dark: "oklch(90% 0.006 265)"
  success: "oklch(47% 0.12 150)"
  warning: "oklch(85% 0.199 91.936)"
  error: "oklch(52% 0.19 25)"
  info: "oklch(50% 0.11 230)"
typography:
  display:
    fontFamily: "DM Sans, system-ui, sans-serif"
    fontWeight: 700
  title:
    fontFamily: "DM Sans, system-ui, sans-serif"
    fontWeight: 600
  body:
    fontFamily: "Inter, system-ui, sans-serif"
    fontSize: "1rem"
  mono:
    fontFamily: "JetBrains Mono, ui-monospace, monospace"
rounded:
  selector: "0.5rem"
  field: "0.5rem"
  box: "0.75rem"
spacing:
  card: "1rem"
  grid: "1rem"
  section: "2.5rem"
components:
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.primary-content}"
    rounded: "{rounded.field}"
  card:
    backgroundColor: "{colors.page}"
    rounded: "{rounded.box}"
---

# Design System: MentoroAI

The values live in `assets/css/input.css`: the two DaisyUI themes at the top,
then numbered sections, then the Studio. This file explains them. If the two
disagree, the stylesheet is right and this file needs an update.

## Overview

**Creative North Star: "The well-kept reference shelf"**

Readers come to find something and to understand it. The page is a sheet of
paper with good type; colour says what kind of thing one is looking at, and one
blue says what can be done. Nothing else asks for attention.

The website is made for reading, the Studio for working, and both are the same
house: same type, same blue, same colours and icons for the kinds of content.
The Studio is denser and has no decoration at all.

**Key Characteristics:**

- white or near-black page, thin lines, no shadows on content
- one action colour, six content colours that never mean "click"
- text about 70 characters wide
- the same component for the same thing on every page

## Colors

A neutral ground with one strong blue.

### Primary

- **MentoroAI blue** (`primary`): links, the main button, the current entry,
  focus. At most one filled button per area.

### Neutral

- **Page / surface / line** (`base-100`, `base-200`, `base-300`): page and cards;
  footer, code and prompt boxes; every border. In the dark a surface is
  *lighter* than the page, and the line is lighter again, so depth reads the
  same way in both themes.
- **Text** (`base-content`): secondary text is the same colour at 75 to 85 %,
  never less. Placeholders stand at 70 %.

### Content colours

`--guide`, `--prompt`, `--tool`, `--usecase`, `--glossary`, each
with a value for light and dark. Applied through `.kind-*` or `data-kind`, always
together with the icon from `partials/_kind_icon.html` and usually the word.

### Named Rules

**The kind rule.** A content colour appears on an icon or a label, never as a
background of a card, a header or a button.

**The status rule.** Success, warning, error and info carry status only, always
with a word or an icon. The warning tone is made for surfaces; warning *text*
uses `.studio-warn`.

## Typography

**Headings:** DM Sans. **Text and interface:** Inter. **Code:** JetBrains Mono.
All fonts are served from the site. The Latin part of Inter and JetBrains Mono is
split off (`*-latin.woff2`, about 20 and 11 KB per weight); the complete files
load only when a page contains other characters. Sources, licences and how the
reduced files are built: `static/fonts/README.md`.

### Hierarchy

- **Page title** `.page-title`: once per page, grows with the screen, balanced lines
- **Lead** `.page-lead`: one or two sentences below the title
- **Section** `.section-title`, `.home-section-heading`
- **Text** `.prose`: `.reading-column` limits it to 60ch, which are about 70
  characters of Inter
- **Small text**: 0.875rem; nothing a person needs is smaller than 0.8125rem

No capital-letter labels above headings and no text in gradients.

## Layout

- Page frame 80rem, 1rem side padding on phones.
- Lists of content `.card-grid`: columns from 20rem, `.is-narrow` from about
  15.5rem for tools.
- Detail pages share one reading axis for breadcrumbs, title and text. From
  1024px a long text has its outline beside it, below that it is folded above.
- Prompt Studio (`.ps-*`): form and result side by side from 1024px, the result
  stays in view. Below that one part at a time, with a bar at the lower edge for
  changing the view and copying.
- Studio: menu 16rem, content, settings 20rem from 1200px. While translating,
  the original takes the place of the settings, which move below.
- Long rows of filters become one swipeable line below 640px.

## Elevation & Depth

Flat. A line separates, a surface groups. Shadows belong to things that lie over
the page: menus, dialogs, messages.

## Shapes

Fields, buttons and chips 0.5rem, cards and panels 0.75rem. No card inside a
card; inside a panel, lines divide.

## Components

- **Buttons** `.btn`: filled for the one main action, outline for the second,
  ghost for the rest. 40px high; small ones carry `.touch-target` on the website.
- **Header menus** `.header-menu`: language and account, as popovers below their
  buttons; the browser closes them with Escape and a click beside them. Languages are
  written in their own language, without flags.
- **Editorial card** `partials/_editorial_card.html`: kind, title, summary,
  facts, action. The whole card is the target through `.card-link`; links inside
  it carry `.card-above`.
- **Tool card** `partials/_tool_card.html`: logo, name, vendor, what it does,
  whether it can be used for free, rating, price model, languages.
- **Chips** `.filter-chip`: links; the current one has `aria-current` and is filled.
- **Reading view** `.reading-switch`: three choices in one frame, the current one
  tinted. It changes spacing and line height inside `[data-reading-view]` and never type
  sizes or widths. Elements with classes of their own keep their spacing.
- **Explained term** `.term-link`, `.term-note`: a glossary link in running text has a dotted
  line. Pressing it shows the short definition beside it, with a link to the entry;
  Escape, the button or a press elsewhere closes it. Never by hovering alone.
- **Tags** `.tag-link`: quiet links to related things.
- **Fields**: visible label `.field-label`, help `.field-help`, error
  `.errorlist` right below the field. Search fields may show their label as
  placeholder, but always have one for screen readers.
- **Message**: top right, `role="status"`, leaves after 8 seconds; errors stay
  until closed. It never covers the page for clicks.
- **Prompt and code** `.copy-block`, `.code-frame`: lines wrap, one button copies.
- **Tables** scroll in their own frame with a shadow at the edge that hides more.
- **Empty state** `.empty-state`, `.studio-empty`: what is missing and the next step.
- **Status in the Studio**: soft badge with a word. Language codes: filled is
  online, framed is saved, dashed with the word "missing" is missing.
- **Foldable rows** `.studio-rowcard`: from four on they start folded.
- **Icons**: Heroicons through the template tags. Decorative ones are hidden from
  screen readers.

States: hover changes surface or line, never the layout. Focus is a 2px ring in
the action colour with 2px distance, everywhere. Disabled controls are faded and
say why nearby. Waiting editors keep their later size and say that the text is
loading.

Motion is limited to 150 to 300 ms for things that open, move or leave, and
switched off with `prefers-reduced-motion`.

## E-mails

Same colours and tone, but their own templates, because mail clients support little
CSS: `docs/EMAIL_SYSTEM.md`.

## Do's and Don'ts

### Do:

- **Do** use a class from `input.css` or a DaisyUI component before writing a new rule.
- **Do** check every change in both themes, at 320px and with doubled text size.
- **Do** put new kinds of content into the six colours' system, icon included.
- **Do** keep class names that articles may contain: `templates/content/richtext_snippets`
  is their list, and Tailwind builds what it finds there.

### Don't:

- **Don't** use coloured gradients, accent bars on cards, or emoji as interface icons.
- **Don't** repeat a number, a badge or a sentence that stands beside it already.
- **Don't** hide information on phones that computers show, unless it is said
  another way.
- **Don't** change the HTML of published texts to make a design work.
