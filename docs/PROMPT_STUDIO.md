# Prompt Studio

The public place for prompts: `/de/prompt-studio/` and `/en/prompt-studio/`.
Free, without an account. Not to be confused with the MentoroAI Studio
([STUDIO.md](STUDIO.md)), where authors write the content of the site.

| Area | Address | What it is |
|---|---|---|
| Create | `/<lang>/prompt-studio/#create` | from a task to a prompt, basic or advanced |
| Improve | `/<lang>/prompt-studio/#improve` | paste a prompt, see what is unclear, revise it beside the original |
| Templates | `/<lang>/prompts/` and the detail pages | the editorial library; works without JavaScript |

Two addresses hand over public things: `?template=<slug>` opens a private copy
of a published prompt, `?tool=<slug>` sets a public tool as the target. Unknown,
hidden and unpublished names give a message and an empty editor.

## What happens to a visitor's text

It stays in the browser. The page works in memory; closing it ends everything.
Only after ticking "Store this project on this device" does it go to
`localStorage` (key `mentoroai-prompt-studio`), and it can be deleted there one
by one or all at once.

What enforces this:

- the page has no form and no request that could carry a visitor's text
- `Content-Security-Policy: connect-src 'none'; form-action 'self'` for this page
- Google Tag Manager is not loaded here, whatever the visitor agreed to; two
  scripts come from other servers, both with a checksum (htmx, Klaro)
- text is written with `textContent` and `value` only, never as markup; variables
  are replaced once, as data
- `e2e/prompt-studio.js` types a marker into every kind of field and looks for it
  in all requests, addresses, headers, cookies, storage and the console

The privacy and cookie policies describe exactly this. **Whoever changes what is
stored or loaded has to change them, too.**

## How it is built

`prompt_studio/` has one view and no model. The rest is in
`static/js/prompt-studio/`, as plain ES modules with an import map
(`templatetags/prompt_studio.py`), no framework and no build step.

| Module | Task |
|---|---|
| `model.js` | one project as plain data; every change returns a new one |
| `fields.js`, `profiles.js`, `blocks.js` | the fields, the eleven areas of use, reusable text blocks |
| `targets.js` | tool, model, agent and mode; hints with their source |
| `compose.js`, `variables.js` | the finished prompt |
| `rules.js`, `structure.js`, `diff.js` | the check, headings in a pasted prompt, comparing |
| `meta-prompt.js` | the order for another AI |
| `history.js`, `versions.js` | undo and redo; versions and test notes |
| `transfer.js`, `storage.js` | project files; storage on the device |
| `main.js`, `ui/` | the page |

`npm test` runs the unit tests of everything except `ui/`.

**A new area of use** is one entry in `profiles.js`, **a new field** one in
`fields.js`, **a new target** one in `targets.js`. Tests refuse entries that
name unknown fields or lack a source. Complete prompts do not belong in the
code: they are editorial content and are written in the MentoroAI Studio.

### The check

Fixed rules, no AI: every finding names its reason, and the page says so. There
is deliberately no score. The levels are "Attention" for contradictions,
"Missing", "Recommended" and "Optional". What an area of use needs is listed as
`needs` in its profile.

### Project files

JSON with `format`, `version` and `project`, described in
[prompt-project.schema.json](prompt-project.schema.json). Files over 5 MB, of
another origin, of a newer version or with anything the schema does not know are
refused, and the open project stays as it is. Changing the shape of a project
means: raise the version, add a migration in `transfer.js`, extend the schema.

## Tools and prompts

`prompts/public.py` answers "which published prompts belong to this tool" for
the filter on the list (`?tool=<slug>`) and for the section on tool pages. It
reads the published assignment, not the draft. Filtered lists keep the address
of the full list as canonical and are not in the sitemap.

## Sources of the hints

Every hint about a product or model comes from its provider and links to the
page. Checked on 27 December 2026.

| Target | Version described | Source |
|---|---|---|
| Claude Code | 2.1.358 | [Best practices](https://code.claude.com/docs/en/best-practices) |
| OpenAI Codex | 0.180.0 | [Best practices](https://learn.chatgpt.com/guides/best-practices.md), [Approvals and security](https://learn.chatgpt.com/docs/agent-approvals-security.md) |
| Gemini CLI | 0.74.1 | [Commands](https://github.com/google-gemini/gemini-cli/blob/main/docs/reference/commands.md), [GEMINI.md](https://github.com/google-gemini/gemini-cli/blob/main/docs/cli/gemini-md.md), [Plan mode](https://github.com/google-gemini/gemini-cli/blob/main/docs/cli/plan-mode.md) |
| GitHub Copilot cloud agent | GitHub.com | [Get the best results](https://docs.github.com/en/copilot/tutorials/cloud-agent/get-the-best-results) |
| Claude | 4.6 and later | [Prompting best practices](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices) |
| GPT | GPT-6.3 | [Prompt engineering](https://developers.openai.com/api/docs/guides/prompt-engineering.md), [Prompting](https://learn.chatgpt.com/docs/prompting.md) |
| Gemini | Gemini 3 | [Prompting strategies](https://ai.google.dev/gemini-api/docs/prompting-strategies) |
| GPT Image | GPT Image 2.6 | [Image generation](https://developers.openai.com/api/docs/guides/image-generation.md) |
| Gemini Image | Nano Banana 3 | [Image generation](https://ai.google.dev/gemini-api/docs/image-generation) |

Not listed because no usable official page could be read that day: Cursor (its
documentation address leads elsewhere) and Midjourney (the documentation refuses
automated access). Both can be entered as free text.

**Due for review: June 2027**, or when a provider releases a new generation. Read
the page, adjust the hint, then `version` and `checked` in `targets.js` and this
table. A hint that cannot be confirmed any more is removed.

## Editorial templates per area of use

As published on 27 December 2026: three prompts, each in German and English.
Start structures, examples and checks exist for all eleven areas; the gaps are
finished templates, to be written in the MentoroAI Studio.

| Area of use | Published templates |
|---|---|
| General and everyday tasks | "Plan Your Next Vacation with AI", "Let AI Optimize Your Daily Schedule" |
| Learning and explaining | "Create Your Personal Learning Assistant with AI" |
| Writing and editing | none |
| Research and fact checking | none |
| Summarising and analysing | none |
| Ideas and creativity | none |
| Work, organisation and marketing | none |
| Programming and debugging | none |
| AI agents and project work | none |
| Data and structured output | none |
| Images and visual design | none |

A suggestion for the order: writing, summarising, programming, research. They
are the tasks the existing guides and use cases already talk about.
