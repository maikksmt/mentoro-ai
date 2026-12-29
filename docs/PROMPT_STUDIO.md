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

It stays in the browser, unless a signed-in user stores a project in the account
(see below). The page works in memory; closing it ends everything.
Only after ticking "Store this project on this device" and choosing a password
does it go to `localStorage` (key `mentoroai-prompt-studio`), encrypted. It can
be deleted there one by one or all at once, also without the password.

What enforces this:

- the page has no form that could carry a visitor's text, and one module that may
  send, `account.js`; a test refuses `fetch` in any other
- a `Content-Security-Policy` for this page: `connect-src 'none'` (for users who switched on
  the storage in their account: only the address of that storage), `form-action
  'self'`, and scripts only from this site, the two exact addresses below, or with
  the nonce of this response
- `Cross-Origin-Opener-Policy: same-origin-allow-popups`. All other pages send
  `same-origin`, so a page that opened the editor, or was opened by it, has no
  reference to its window and cannot read the text on the screen
- Google Tag Manager is not loaded here, whatever the visitor agreed to; two
  scripts come from other servers, both with a checksum (htmx, Klaro)
- text is written with `textContent` and `value` only, never as markup; variables
  are replaced once, as data
- `e2e/prompt-studio.js` types a marker into every kind of field and looks for it
  in all requests, addresses, headers, cookies, storage and the console, also on
  other public pages and in other tabs, with the consent for analytics given

The privacy and cookie policies describe exactly this. **Whoever changes what is
stored or loaded has to change them, too.**

### Why stored projects are encrypted

`localStorage` belongs to the whole origin, not to a page. Google Tag Manager is
absent here, but after consent it runs on the other public pages, and a script
there may read everything the origin stores. Stored as plain text, a prompt would
have been readable by every tag somebody adds to the container. There is no sign
that this happened, and the plain format was never released.

| Way | Judgement |
|---|---|
| Encryption with a password the visitor chooses | **chosen.** Other pages and scripts see only cipher text; works with the present hosting |
| An origin of its own, such as a subdomain | the strongest separation, also against the limits below. Needs a domain, a certificate, hosting and a way to hand over templates. The owner decided against it on 27 December 2026 |
| Encryption with a key the browser keeps, also a non-extractable one in IndexedDB | no: every page of the origin could use the same key |
| IndexedDB, `sessionStorage`, another key name | no separation within an origin; `sessionStorage` would also not outlive the tab |
| No analytics on the whole site | would remove the present reader, but changes the strategy for analytics: not decided here |

How it works (`storage.js`, Web Crypto only, no library): PBKDF2-SHA-256 with
600,000 rounds and a random salt makes the key from the password (at least 12
characters). Each project is compressed and encrypted with AES-256-GCM, title and
date included, with a new nonce at every save and bound to its id and revision.
The key cannot be exported, lives in the memory of the tab and is gone with it.
Nobody can recover a forgotten password; the page says so before the first save.

**What this does not cover.** Other pages of the site can see that projects are
stored, how many and roughly how large. A script that is not merely curious but
hostile and runs on another page could delete them or imitate the editor and ask
for the password; the CSP of one page cannot prevent what happens on another.
Weak passwords can be guessed by whoever has a copy. Only an origin of its own
would close the first two; they are accepted. A project file that a visitor downloads is plain text.

### Projects in the account

Voluntary, and off until a user allows it on the account page. Then each project is
stored nowhere, in the account or on the device. Everybody else gets the page as it
was. In the account signing in is enough; there is no second password. Decided by
the owner on 29 December 2026, together with the optional extra password.

| | Signing in only | With an extra password |
|---|---|---|
| Who can read what is stored | the user; technically also whoever controls the server | only who knows the password |
| A copy of the database alone | reveals no name and no text | the same |
| Password of the account forgotten | reset it, nothing is lost | the same |
| Extra password forgotten | - | the projects are lost, "Delete everything in the account" starts anew |

- **On the server** (`encryption.py`): AES-256-GCM, bound to account and project. The
  keys are in the environment, not in the database. The models are not in the Django
  Admin.
- **Extra password** (`account.js`, `seal.js`): the browser seals the project as it
  does for the device, before sending it. The server gets a sealed test value, never
  the password, and from then on refuses readable text. Existing projects are sealed one after the
  other; if that is interrupted, the page says how many are left and continues.
- **Limits**: 100 projects, 2 MB each, 20 MB per account (`account.py`).
- **Several devices**: saving and deleting name the revision they are based on. If
  another device was quicker, nothing is overwritten or deleted, and the state here can
  be stored as a copy. A page without changes of its own takes over the newer state when
  somebody returns to it. "Delete everything" and switching off mean everything, whatever
  its revision.
- **No connection**: the page keeps trying and asks before leaving. The browser chooses
  the name of each revision. If a save arrived but its answer was lost, the page therefore
  recognises its own state.
- **Setting or removing the extra password** goes project by project and keeps the
  revisions, so it can be interrupted and continued, and other open pages stay current.
- **Deleting**: one, all, by switching off, or with the user. All of it is final.

What it does not cover:

- A hostile script on another page of the site runs with the session of the user and
  could fetch projects that have no extra password. That is the reason why projects on
  the device are encrypted, and it is a further reason to offer the password here.
- The encryption with the extra password runs in code that this server delivers. It
  protects what is stored, also against somebody who copies database and keys. It does not
  protect against a server that delivers changed code, nor against a compromised device.
  Do not promise more than that in texts.
- Number, size and time of the projects are visible in the database.

### Operating the storage in the account

Everything here is done by the owner on the server. Without a key the function does not
exist for anybody, so the release itself needs no preparation.

**Setting it up**

1. Create a key, best on your own computer:
   `python3 -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"`
2. **Keep it outside the server first**, for example in a password manager, separate from
   the backups of the database. Whoever has both can read projects without an extra
   password. Whoever has only the backup can never read any of them, and neither can you.
3. Put it into `.env` as `DJANGO_PROMPT_STORAGE_KEYS=...`. The file must be readable only
   for the user of the application (`chmod 600`). The key belongs in no repository, chat or
   ticket.
4. `python manage.py check` reports a key that cannot be used, without showing it.
5. Restart the application. The account page now offers "Prompts in your account".
6. The web server must accept requests of 2 MB for `/<language>/prompt-studio/account/`
   (nginx: `client_max_body_size`). A lower limit does no damage; the page then says that
   the project is too large.

**Changing the key**: once a year, when somebody with access leaves, or at once if the key
may be known to others.

1. Make a backup of the database and create a new key as above.
2. Put the new key in front, separated by a comma: `DJANGO_PROMPT_STORAGE_KEYS=new,old`.
   Check and restart. New saves use the first key; every listed key can open.
3. `python manage.py reencrypt_prompt_projects` only counts and writes nothing.
4. `python manage.py reencrypt_prompt_projects --apply` encrypts older projects with the
   first key. It can run while the site is in use and be repeated after an interruption.
   Texts, revisions and dates stay. Projects with an extra password stay sealed; only the
   outer encryption is renewed.
5. Run it once more without `--apply`. Only if it says that older keys are no longer needed,
   remove the old key from `.env` and restart.
6. Keep the old key outside the server as long as backups from before exist. Note which
   key belongs to which period.

A new key does not help against somebody who already has a copy of the database and the
old key.

**Restoring a backup of the database**

1. Before opening the site, put into `.env` all keys that were in use up to the time of the
   backup, the current one in front.
2. After restoring, run `reencrypt_prompt_projects` without `--apply`. "Not readable with
   any configured key: 0" means that every project can be opened. Otherwise a key is missing.
3. Projects that users deleted after the backup are back. Pages that are still open meet a
   conflict instead of overwriting; their state can be stored as a copy.

**If something is wrong with the keys**

| Situation | What happens | What to do |
|---|---|---|
| No key | The function is hidden. Projects stay in the database; their users see that on the account page and can delete them. | enter the key, restart |
| A key has the wrong form | The same, for all keys in the list. The log and `check` say so. Everything else works. | correct it, restart |
| A valid key is missing | Projects encrypted with it appear as damaged. Nothing is overwritten. | add it to the list, restart |
| The key is lost | These projects cannot be opened by anybody. | inform the users; they can delete them |

**Switching the function off for everybody**: make sure the key is stored outside the
server, remove `DJANGO_PROMPT_STORAGE_KEYS` from `.env` and restart. Nothing is deleted;
with the same key everything is back. Do not delete rows, and do not reverse the migration
`0001_account_storage`: it removes every project.

### Storing, deleting and several tabs

- Every operation answers `{ok}` or `{ok: false, reason}`; nothing throws. The page
  says "deleted" only after reading the storage again and finding it gone. If
  deleting fails, the tick stays and the message says why.
- A project deleted in one tab is not stored again by another one that still has it
  open. That tab keeps the text on the screen and says that it is no longer stored.
- If two tabs changed the same project, the second one stores its state as a copy
  instead of overwriting the first.
- Deleting concerns the state a tab has open or its list shows. A newer one from
  another tab stays, and a message says so.
- Data that cannot be read is neither used nor overwritten; it can be deleted.
- Without storage or Web Crypto, everything except storing works.

### Nothing is lost silently

- Turning a field into a section, adding text blocks, variables or versions checks
  for room first. If there is none, the source stays and a message says so.
- Leaving asks if something would be lost, including pasted text, an answer of
  another AI and feedback that were not applied yet. Changing the language does,
  too. Switching between Create and Improve keeps both.
- Limits are in one place (`LIMITS` in `model.js`) and hold for editing, export and
  import. An export is read back before it is offered; one the import would refuse
  is not offered.

### Tests that changed with the encryption

| Before | Now | Why |
|---|---|---|
| storage tests in `transfer.test.mjs`: plain projects in `localStorage` | `storage.test.mjs`: nothing readable is stored, wrong password, damaged data, deleting, several tabs | the storage is encrypted and answers later |
| an imported field over 200,000 characters is refused | only the whole file is limited, to 20 MB | a project that was valid while writing could not be read back |
| `test_footer.py` looks for `klaro.show` in the link | it looks for `data-cookie-settings`; `e2e/readers.js` clicks the link | the inline handler was removed for the stricter policy |

## How it is built

`prompt_studio/` has the page and, for projects in accounts, two models and a small
JSON interface (`account.py`). The rest is in
`static/js/prompt-studio/`, as plain ES modules with an import map
(`templatetags/prompt_studio.py`), no framework and no build step.

| Module | Task |
|---|---|
| `model.js` | one project as plain data; every change returns a new one |
| `fields.js`, `profiles.js`, `blocks.js` | the fields, the eleven areas of use, reusable text blocks |
| `targets.js` | the AI tool and what follows from it; hints with their source |
| `compose.js`, `variables.js` | the finished prompt |
| `rules.js`, `structure.js`, `diff.js` | the check, headings in a pasted prompt, comparing |
| `meta-prompt.js` | the order for another AI |
| `history.js`, `versions.js` | undo and redo; versions and test notes |
| `transfer.js` | project files |
| `storage.js`, `account.js`, `seal.js` | storage on the device, in the account, and the encryption both use |
| `main.js`, `ui/` | the page |

`npm test` runs the unit tests of everything except `ui/`.

**A new area of use** is one entry in `profiles.js`, **a new field** one in
`fields.js`, **a new target** one in `targets.js`, plus one in `PRODUCTS` there. Tests refuse entries that
name unknown fields or lack a source. Complete prompts do not belong in the
code: they are editorial content and are written in the MentoroAI Studio.

### The AI tool

Visitors name one thing, the tool. `PRODUCTS` in `targets.js` says what follows:
Claude Code is an agent with models from Anthropic, so mode and model are set and
not asked. The model is asked only where a tool offers several providers (Cursor,
GitHub Copilot, Google Antigravity, Aider, OpenCode) and for an API without a
known tool. A tool that is not listed gets no tips and no claims. Tools the catalogue marks
as taking no prompts are not offered, and `?tool=` with one of them says so. The tool decides
which tips appear; only the modes for an API and for images change the prompt.

An order for an agent stays when the area of use changes only if the area or the
tool fits it. Projects of the first release named the agent beside the tool; on
opening, the agent becomes the tool (`joinAgent`). The shape of the file is the same.

### Placeholders

Pasting a prompt or opening a template turns every `{{name}}` into a variable, with
an input for its value at the top. "Basic" shows the values alone, "Advanced" also
meaning, example and whether a value is needed.

### The check

Fixed rules, no AI: every finding names its reason, and the page says so. There
is deliberately no score. The levels are "Attention" for contradictions,
"Missing", "Recommended" and "Optional". What an area of use needs is listed as
`needs` in its profile.

### Project files

JSON with `format`, `version` and `project`, described in
[prompt-project.schema.json](prompt-project.schema.json). Files over 20 MB, of
another origin, of a newer version or with anything the schema does not know are
refused, and the open project stays as it is. Changing the shape of a project
means: raise the version, add a migration in `transfer.js`, extend the schema.

## Ways into the area

Menu, footer, home page, "What to find" and the empty search each have one entry,
"Prompt Studio". The templates follow in the navigation of the area. Links to the
list or to a single template stand only where the context calls for them: search
results, current content, tool pages, guides, and for visitors without JavaScript.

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

The guide "How to Improve Your Prompts" (#127) is published in both languages. Neither
it nor the missing templates hold back the release of the Prompt Studio.

A suggestion for the order: writing, summarising, programming, research. They
are the tasks the existing guides and practical examples already talk about.
