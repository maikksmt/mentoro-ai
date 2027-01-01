---
name: MentoroAI
description: One design for the public website, the account, the Studio and the e-mails, in light and dark.
tokens: assets/css/tokens.json
typography:
  heading: Lexend
  text: Source Sans 3
  code: JetBrains Mono
---

# Design System: MentoroAI

Binding for everything people see: website, account, MentoroAI Studio, e-mails, new
functions and graphics. Accepted by the owner in December 2026 ("Design E, knowledge
architecture").

## 1. Where to look

| Question | Source |
|---|---|
| Which value? (colour, size, radius, width, breakpoint, duration) | `assets/css/tokens.json`, explained in [docs/DESIGN_TOKENS.md](docs/DESIGN_TOKENS.md) |
| Which rule? | this file |
| Which icon means what? | [docs/ICONS.md](docs/ICONS.md) |
| Which components are there? | sections 6 and 7; markup in `templates/partials` |
| How is it built? | `assets/css/base.css` (structure, components), then `assets/css/input.css` (how pages and areas look) |
| Who may use the logo and the graphics? | [docs/BRAND_ASSETS_LICENSE.md](docs/BRAND_ASSETS_LICENSE.md) |

If two sources disagree: the owner's decisions first, then this file, then the code.

Sources of the logo, generators of the brand assets, templates for social media and the
visual catalogue of all components are kept in a private repository, the design lab.
This repository holds only what the website needs.

## 2. The idea, and what is fixed

**A register.** MentoroAI sorts knowledge into five areas. Each has its coloured divider: the
current entry of the main navigation is a tab and runs without an edge into the head of
the page.

**An area is a colour, an action is ink.** The colour of an area says where you are or what
kind of thing an entry is. Buttons, links and focus are dark blue in every area.

Fixed, and only changed when the owner asks for it:

- the colours, the three font families, the logo, the five area icons
- open lists with lines instead of cards
- one left edge from the header to the footer
- at most one coloured surface per page: the head of the page, the narrow band on detail
  pages, the five fields on the home page
- light and dark are of equal rank; website and Studio have one identity

## 3. Colour

Every colour has a role. Look for the role, not for the shade.

| Group | For | Never |
|---|---|---|
| Brand `brand-*` | the arches and the seal of the logo, in files | in the interface |
| Ground `color-base-*`, `line`, `quiet`, `field` | page, surface, text, divider, quiet text, border of a field | a grey of your own beside them |
| Area `guide`, `prompt`, `tool`, `usecase`, `glossary` | `-fill` head, tab, label; `-tint` quiet surface on hover; `-accent` a narrow mark; without addition: text | button, link, focus, status |
| Action `color-primary` | buttons, links, focus | as a decorative surface |
| Status `color-success`, `-warning`, `-error`, `-info` | the answer to an action, the state of a process | areas, decoration |

- Components use `--area-fill`, `--area-tint` and `--intent`. `.kind-…` or `data-kind` on an
  element above them sets which area applies.
- Text on the surface of an area is `color-base-content`, in both themes.
- Required contrasts stand as `contrast` in the token file and are calculated by every test
  run: 4.5:1 for text, 3:1 for borders of fields, states and icons with a meaning.
- Dividers (`line`) are quieter than 3:1 on purpose. They structure and carry no information.
- Colour never carries a meaning alone. A word, a symbol or a line goes with it.

## 4. Type

| Role | Font | Class or token |
|---|---|---|
| Title, one per page | Lexend 600 | `.page-title`; home page `text-home-title`, forms `text-form-title`, Studio `text-studio-title` |
| Section | Lexend 600 | `.section-title`, `h2` in a text |
| Subheading | Lexend 600 | `h3` in a text |
| Name of an entry | Lexend 600, in side lists 500 | `text-entry` |
| Navigation, button, label | Lexend 500 | `.btn`, `.global-nav-item`, `.kind-label` |
| Lead | Source Sans 3 400 | `.page-lead` |
| Long text | Source Sans 3 400 | `.prose`, `text-reading` |
| Interface, form, table | Source Sans 3 400, labels 500 or 600 | `text-body`, `text-compact` |
| Facts, numbers | Source Sans 3 400 | `text-meta`, `text-small`; smallest size `text-fine` |
| Code, prompt | JetBrains Mono 400 | `code`, `pre` |

- Sizes are in `rem`, so that they follow the setting of the browser. Titles grow with the
  window (`clamp`), sections have a second size from `screen-md`.
- The **reading views** change size, line height and spacing of the text only, never the
  headings of the page.
- Lines of text are at most as wide as `container-text`, beside an outline
  `container-text-outlined`.
- Lexend has no italic, and `font-synthesis: none` prevents an artificial one.
- No capitals throughout, no small capitals, no label above a heading. Arrows and ticks are
  icons, not characters: the fonts do not contain them.
- Source Sans 3 runs smaller than Lexend; `size-adjust: 104%` in `@font-face` evens that out.
- `Lexend Fallback` and `Source Sans 3 Fallback` are no fonts of their own. They scale a font of the device,
  so that nothing moves when ours arrive.
- All fonts come from this site. Their origin and licences are in `static/fonts/README.md`.
  **Never change or reduce the files of Lexend and Source Sans 3**; their names are reserved, and a test
  compares checksums.

## 5. Layout

| Surface | Rule |
|---|---|
| Page | at most 80rem wide, margin `--page-gutter`; everything starts at the same left edge |
| Overview | coloured head with icon, title and lead, then one row of filters, the number of results, the list |
| Detail page | narrow coloured band with the path, neutral sheet with title and facts, below it the text on the left and what goes with it on the right (`container-side`) |
| Long text | outline on the left from `screen-lg`, third column on the right from `screen-wide`; below that both stand above and under the text |
| Grid list | one column, two from `screen-pair`, three from `screen-triple`; lines in the middle of the gaps |
| Row list, table | a line between the entries, distance `spacing-row`; wide tables scroll in their own frame |
| Form | one column, `container-form`; the label above the field |
| Studio | menu on the left from `screen-lg`, otherwise behind the menu button; editor with a sticky bar, margin column from `screen-wide` |

- What structures the page uses a `spacing-*` token. Distances inside a component follow
  Tailwind's grid (0.25rem, half steps allowed).
- Columns depend on widths in `rem` or on `@container` as soon as they would get too narrow
  with doubled text size.
- Lists, tables and bands have no radius and no shadow. Only what floats above the page has one.
- Small screens first. Every view works at 320 pixels without scrolling sideways, and with
  text twice as large.

## 6. Components

- **Buttons** `.btn`: one filled button per view for the main action, outline for the
  alternative, neutral for tools, ghost for resetting. Deleting is a red link first; only the
  question that follows has a red surface.
- **Header menus** `.header-menu`: language and account, as popovers below their buttons.
  Languages are written in their own language, without flags. Browsers without
  popovers open them while the button or the menu is in use.
- **Entry of a list** `partials/_editorial_card.html`: kind, title, summary, facts. The whole
  entry is the target through `.card-link`; links inside it carry `.card-above`.
- **Tool** `partials/_tool_card.html`: with `full` the entry of the catalogue with all facts,
  otherwise logo, name and one sentence.
- **Side list** `partials/_side_list.html`: pages beside a text. Where kinds are mixed, the word
  stands above the title; where all are of one kind, pass `kind` and it is left out, because
  the heading says it. A screen reader hears the kind exactly once.
- **Tools beside a text** `partials/_side_tools.html`: always with the public list from the view,
  never `object.tools.all`.
- **Search hit** `.search-hit`: icon and word of the area, title, summary.
- **Kind of content** `.kind-label`: the word beside its icon, on the colour of the area in main
  lists, quiet elsewhere.
- **Chips** `.filter-chip`, **tags** `.tag-link`: links; the current one has `aria-current`.
- **Reading view** `.reading-switch`, **explained term** `.term-link` and `.term-note`,
  **outline** `partials/_outline.html`.
- **Fields**: visible label `.field-label`, help `.field-help` with the id the field points to,
  error `.errorlist` right below the field.
- **Message**: `role="status"`, leaves after 8 seconds; errors stay until closed.
- **Prompt and code** `.copy-block`, `.code-frame`: lines wrap, one button copies.
- **Empty state** `.empty-state`, `.studio-empty`: what is missing and the next step.
- **Blueprints** `templates/content/richtext_snippets`: published articles contain their class
  names. They stay, and so do the `@source inline` lines in `base.css`.
- **Notice in a text** `.not-prose`, `.alert`: its links are underlined like those around it, the
  line under an explained term in `--glossary`. On a full colour (`.alert-info`, `-success`,
  `-warning`, `-error` without `.alert-soft`) link, line and focus ring have the colour of the text
  there, explained terms too.
- **Editor**: `static/css/tinymce-editor.css` loads the stylesheet of the website. New rules for
  texts belong into `.prose`, never into a version for the editor.

Date, vendor and price stand where they help to choose: in the catalogue and on detail pages,
not in side lists.

## 7. States

| State | Sign | For assistive technology |
|---|---|---|
| Hover | underline, or the surface one step darker | no information that is missing otherwise |
| Focus | ring in `color-primary` with a gap; on area colours, full notices and neutral buttons in the colour of the text | `:focus-visible`, never removed, at least 3:1 to its ground |
| Current, chosen | tab, line or filled surface | `aria-current`, `aria-pressed`, `aria-selected`, `checked` |
| Disabled | pale, no reaction; what is missing stands beside it | `disabled`, for links no `href` |
| Loading | a sentence in the place of the result | `role="status"` |
| Success, note | surface, symbol, sentence | `role="status"` |
| Warning, error | also at the field: border, symbol and sentence right below | `role="alert"`, `aria-invalid`, `aria-describedby` |
| Empty | what is missing and what you can do now | ordinary text |

The current entry of the main navigation has the surface of its area **and** a line: at the top,
in the menu on a phone at the left, below the icon of the search. A surface alone would be
nothing but colour.

Motion answers an action and lasts at most `motion-leave`. With `prefers-reduced-motion` there is
none; the state stays visible.

## Icons and graphics

### Logo

| Version | File in `static/marke` | Use |
|---|---|---|
| Mark | `zeichen-hell.svg`, `zeichen-dunkel.svg` | where "MentoroAI" stands beside it as text: header, Studio |
| Small seal | `siegel-klein.svg` | below 24 pixels, browser tab |
| Seal | `siegel.svg` | where it needs a ground of its own: app icon, profile picture |

`hell` (light) and `dunkel` (dark) name the **ground** the file stands on. Other versions, such as mark
and name in one file or in one colour, are in the design lab and come here only when a page needs them.

- Clear space all round: half the height of the mark. In the header its accepted layout counts.
- Never turn, stretch, recolour, crop, outline or put it on the colour of an area or on a photo.
- `favicon.ico` comes from `siegel-klein.svg`, all `apple-touch-icon-*.png` and `logo-512.png`
  from `siegel.svg`. All are built in the design lab, never by hand.

### Area icons

Shown by `partials/_kind_icon.html`, drawn in `templates/marke/` on a field of 24 × 24. Open book: guides. Speech bubble with
pen: Prompt Studio. Tool case: tools. Shop with awning: practical examples. Triangle above lines of
text: glossary.

- One part black, one white, exchanged in the dark. No frame, no tile, no area colour in the icon.
- Sizes only through `size-icon-*`, never below 16 pixels.
- The name of the kind always stands beside it, so the icon is hidden from screen readers.
- Areas and kinds of content never get a Heroicon.

### Icons of controls

Heroicons 2, unchanged. One icon has one meaning on the whole website: [docs/ICONS.md](docs/ICONS.md).

- `outline` for buttons, menus and messages, `mini` in lines of text, `micro` beside small type,
  `solid` only where it already stands. If a line looks too thin, the version is wrong; never change
  its width.
- With text an icon is decoration: `aria_hidden="true"`, on the left. Only "on" and "out"
  (`arrow-right`, `arrow-up-right`) stand on the right.
- Without text the control needs a name (`aria-label`: verb and object).

### Graphics in articles

A graphic has to show something the text explains less well: an order, a difference, a connection.
Otherwise leave it out. Examples: `templates/content/ai_history/graphics/`.

- Field 640 wide like the text, equal parts in equal sizes. A divider above and below instead of a frame.
- Three widths of line: 1 for connections, 2 for outlines, 3 for what matters. No shadows,
  gradients or patterns.
- The colour of the text for everything, ink for the one thing that matters. Area colours only if
  the areas themselves are meant.
- Only single words and numbers inside the drawing; sentences stand beside it as HTML, so that they
  stay readable on a phone and can be translated.
- A heading, one sentence of context and the graphic in words to open. It works in both themes and
  languages and at 320 pixels.
- No brains, robots or glowing nets. Source and licence stand with every file.
- If a graphic needs a place holder in the editor: `static/img/example.svg`. **Keep this name**, the
  Studio recognises forgotten place holders by it.

### Preview pictures for shared links

Pages without a picture of their own use `static/img/og-de.png` or `og-en.png` after the language
of the page. Pictures of articles and tools come first ([docs/SEO_GEO.md](docs/SEO_GEO.md)).

## 8. Accessibility

The goal is WCAG 2.2 AA. Besides contrast, states and reflow:

- Everything works with the keyboard, in the order of reading. Dialogs keep the focus and give it back.
- One `h1` per page, no level left out. Landmarks and lists come from HTML, not from ARIA.
- Links name their target, buttons their action. The visible text is part of the accessible name.
- Targets: buttons at least 40 pixels high, rows and fields for a finger `size-target`; smaller only
  in bars and lists and in the Studio, never below 24.
- In high contrast mode (`forced-colors`) a line carries what a surface carries otherwise.
- The cookie dialog comes from Klaro and is part of this: its colours are mixed from the tokens in
  `assets/css/base.css`. No button may look stronger than the others. After an update of Klaro run
  `e2e/run.sh flows readers`, which measures every text, switch and focus in both themes.
- Print is always light and only the content.
- A closed dialog is `display: none`, otherwise it does not take the focus when it opens. What is
  fixed to the lower edge needs `scroll-padding`.
- Without JavaScript content, navigation, search and forms work, in the light theme.

## 9. Website and Studio

The same: colours, fonts, icons, buttons, fields, messages, states. Different on purpose:

| | Website | Studio |
|---|---|---|
| Task | read, understand, discover | get editorial work done |
| Density | `text-body` and larger, much air | `text-small` to `text-compact`, `btn-sm` |
| Navigation | header with tabs | menu at the side, the current area as a filled row |
| Head | coloured, with icon and lead | neutral, title and one action |
| Lists | grid with text | rows with languages and status |
| Frames | only around prompts and code | around entries that are moved in the editor |

E-mails share colours and tone but have their own templates: [docs/EMAIL_SYSTEM.md](docs/EMAIL_SYSTEM.md).

## 10. Extending it

1. Look for an existing component. What exists is used, even if it only nearly fits.
2. If a variant is missing, extend the component instead of putting a second one beside it.
3. A new component needs two places that use it, or a function that asks for it. Markup as a
   partial, classes named after their purpose, values only from tokens.
4. It is finished when it has all states of section 7 and works in both languages and themes, at
   320 pixels, with text twice as large and with the keyboard alone.
5. A new token only for a role that does not exist yet.

| Anybody, and any AI agent, within a task | Needs the owner's approval |
|---|---|
| use existing components and tokens | value or meaning of a colour, font family, logo, area icons |
| add a missing state to a component | a new colour or type token, a sixth area |
| fix technical faults that do not change the picture | every visible change to an accepted page |
| add a Heroicon with a new meaning to `docs/ICONS.md` | cards, shadows, animations or decoration where there are none today |
| | a new dependency or framework, another version of Tailwind or DaisyUI |

After a change to a value: `python scripts/build_tokens.py`, `npm run build`, then
`python manage.py test core.tests.test_design_tokens`. Never change the HTML of published texts to
make a design work.
