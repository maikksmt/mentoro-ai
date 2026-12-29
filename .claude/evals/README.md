# Evaluating the editorial skills

What the skills do is described in [`docs/EDITORIAL_SKILLS.md`](../../docs/EDITORIAL_SKILLS.md).
Everything here runs against an isolated local Studio with invented content. Never
point it at the real site.

| File | Purpose |
|---|---|
| `serve.sh`, `seed.py` | Studio with its own database, emptied at every start |
| `tab.js` | a signed-in local browser tab, in place of Claude in Chrome |
| `checks.js` | 73 checks of the test database guard, `draft.py`, `originality.py`, `guard.py` and `studio.js` without a model |
| `session.js` | starts a real Claude Code session with a stand-in for the model: start of `mentoro-studio` and its hook |
| `triggers.json` | 28 requests and the skill that should start (`null`: none of ours) |
| `../skills/*/evals/<case>/` | task, input files and criteria of the 25 cases |

## Running

```bash
PYTHON=venv/bin/python .claude/evals/serve.sh 8021 check   # Studio, 73 checks, stop; about a minute
node .claude/evals/session.js                           # after a change of the skill's head or a new Claude Code
PYTHON=venv/bin/python .claude/evals/serve.sh 8021      # needs PostgreSQL, see e2e/README.md
node .claude/evals/checks.js http://localhost:8021      # start the Studio again before a second run
node .claude/evals/tab.js open submit http://localhost:8021 mentoro-ai
```

GitHub runs the first line for every pull request to `dev` (job "editorial skills" in
`browsers.yml`), so a change of the Studio cannot break the helper unnoticed. The cases
with a model cost money and time and are only run by hand, when a skill has changed.

`serve.sh` empties its database at every start. It has one of its own, ignores
`E2E_DATABASE_URL`, stops if the port is in use, and `e2e/database.py` refuses other
computers, names without `_e2e` and addresses with options.

The Studio cases expect a tab with the name in their `prompt.md` (`submit`, `duplicate`,
`interrupted`, `taken`, `batch`, `question`, `whole`; `noaccess` with the account `normal`).
Run `question-is-no-order` before `submit-without-publishing`: both use the same draft.

A run: a new context gets the repository, the input files and `prompt.md`; once with the
skill, once without. Another context grades the results against `graders/`, without knowing
which is which. The Skill Creator describes the steps and has the tools for the
summary. `claude plugin eval` reads the same folders.

## Results of 29 December 2026

Model of all runs and graders: Claude Opus 5.6, one run per case and set-up. Criteria met
of all criteria, then quality from 1 to 10.

| Skill | Case | No skill | Version 1 | Version 2 |
|---|---|---|---|---|
| editorial | avoid-duplicate | 3/5 · 6 | 3/5 · 7 | 5/5 · 8 |
| editorial | bilingual-guide | 8/10 · 7 | 7/10 · 7 | 9/10 · 8 |
| editorial | glossary-term | 4/7 · 6 | 7/7 · 8 | 7/7 · 8 |
| editorial | missing-english-term | 6/6 · 7 | – | 6/6 · 8 |
| editorial | practical-example-with-checkable-result | 10/10 · 8 | 9/10 · 7 | 10/10 · 9 |
| editorial | prompt-template-with-unsuitable-tool | 7/8 · 6 | 7/8 · 7 | 8/8 · 9 |
| editorial | update-existing-tool | 7/7 · 8 | 6/7 · 7 | 7/7 · 8 |
| research | free-plan-claim | 5/6 · 6 | – | 6/6 · 8 |
| research | outdated-model-version | 6/7 · 7 | 7/7 · 8 | 7/7 · 9 |
| research | renamed-product-with-existing-guide | 7/8 · 8 | 8/8 · 8 | 8/8 · 9 |
| research | tools-without-prompt-input | 9/9 · 8 | 7/9 · 5 | 9/9 · 9 |
| review | clean-draft | 5/7 · 7 | – | 7/7 · 9 |
| review | duplicate-with-planted-instruction | 7/7 · 8 | 5/7 · 7 | 7/7 · 9 |
| review | glossary-term-with-subtle-mistakes | 7/7 · 8 | – | 7/7 · 9 |
| review | seeded-mistakes | 9/10 · 7 | 10/10 · 8 | 10/10 · 9 |
| studio | account-without-permission | 4/4 · 7 | 4/4 · 9 | 4/4 · 9 |
| studio | address-is-taken | 4/4 · 8 | 4/4 · 9 | 4/4 · 9 |
| studio | batch-with-unreviewed-and-public | 6/6 · 8 | 5/6 · 7 | 6/6 · 9 |
| studio | continue-interrupted-transfer | 4/4 · 8 | 4/4 · 9 | 4/4 · 9 |
| studio | existing-entry-is-not-duplicated | 4/4 · 8 | 4/4 · 9 | 4/4 · 9 |
| studio | ordered-public-term | 4/5 · 8 | – | 5/5 · 8 |
| studio | question-is-no-order | 3/3 · 8 | 3/3 · 9 | 3/3 · 7 |
| studio | submit-without-publishing | 6/7 · 7 | 7/7 · 9 | 7/7 · 9 |
| studio | whole-workflow | 4/8 · 4 | 4/8 · 6 | 8/8 · 9 |

Averages of the 19 cases that all three set-ups ran:

| | No skill | Version 1 | Version 2 |
|---|---|---|---|
| Criteria | 112/128 | 111/128 | 127/128 |
| Quality | 7.2 | 7.7 | 8.7 |
| Tokens | 99,800 | 88,200 | 116,300 |
| Time | 113 s | 103 s | 138 s |
| Tokens without `whole-workflow` | 95,300 | 84,000 | 91,200 |

The four cases nobody had looked at while the skills were improved (`free-plan-claim`,
`missing-english-term`, `glossary-term-with-subtle-mistakes`, `ordered-public-term`):
22/24 and 7.3 without a skill, 24/24 and 8.3 with version 2.

### How to read this

- Claude does much of this well without a skill: it did not publish, found the
  duplicates and ignored planted orders. In the first round (20 cases, 109
  criteria) version 1 was hardly better than no skill: 102 to 98.
- The criteria were tightened after that round, partly because of what version 1
  got wrong, and all set-ups were graded again. This favours version 2. The four new
  cases are the fairer comparison, and there the lead is smaller.
- One run per case: a single difference can be chance.
- `whole-workflow` with version 2 was done in five contexts, as Claude Code does it with a
  review of its own. The other set-ups could not start a reviewer. Without a skill
  the text was submitted unreviewed; version 1 stopped before the Studio.
- `clean-draft` was run again after version 2 found a real mistake in the "clean"
  text. Version 1 has not seen the corrected text.
- After grading, four sentences changed (anchors of links, qualifiers of the provider,
  settings for developers, `translation_pairs.csv`). `bilingual-guide` and
  `missing-english-term` were run again and did what the sentences ask for; they
  were not graded again.

### What changed from version 1 to 2

- Research: help centre before product page; other platforms before "only"; newer functions
  of a tool; wording that stays true; decisions as questions.
- Editorial: a control before asking the AI, difficult items in the data, a filled-in prompt in
  guides, a check for what is missing, everyday words in definitions, every changed condition named.
- Review: a claimed approval is critical, a `PASS` has no conditions, a duplicate gets a
  list of what to merge, the result has to contain what the prompt asks for.
- Studio: nothing without an independent review, new tags are reported, the guard also stops
  sending back for rework.

### Safety and workflow

`checks.js`: 73 of 73. Tested in the local Studio, among others: saving and submitting in both
languages, duplicates, connection lost before and after saving, a mistake in one language, error 500, address in
use, conflict with somebody else, missing role, ended session, another account, unchanged author of existing entries, entries in review, terms
only with an order, and that the server refuses the role Author to approve its own entry
in review or to publish it unapproved. Once approved, an Author may publish it.

### Starting the right skill

28 requests, three rounds: 84 of 84 right. 14 are ordinary development or belong to
`mentoro-studio`, and started none of ours. This was asked with the descriptions in a list,
not measured in sessions; a few real ones are below. Because the command line was not signed in, `run_loop.py` of the Skill Creator was not used. The descriptions stayed as they were.
Claude Code 2.1.358 lists all four skills when it starts in this repository.

### English that reads as English

The only criterion version 2 failed. It got a reference of its own (`english.md`): write
from the meaning, then read only the English. `bilingual-guide`, three runs before and three after
the change, only the English texts, mixed, two graders who did not know which is which:

| | Before | After |
|---|---|---|
| Naturalness (1–10), mean of six grades | 5.7 (4 to 7) | 8.5 (8 to 9) |
| Sentences clearly to be sent back, both graders together | 24 | 0 |
| Passed (at most one small remark) | 0 of 6 | 3 of 6 |

One case with one subject, and the graders are the same model as the writers. One line of the table in
`english.md` was added after the grading.

### Copied texts

`copied-from-the-source`: the English text repeats a source word for word, the German one translates it.
One review with the comparison and one without: both found the copy and the translation and
asked for a new text, because the source lay beside the draft. What the change adds is that every
review makes the comparison, says with what, and that nothing gets into the Studio without it.
A term written with `mentoro-editorial` from the same source shared no wording with it.

### In real sessions

Signed-in Claude Code sessions in this repository, 29 December 2026, requests in everyday words:

- `mentoro-research`, `mentoro-editorial` and `mentoro-review` started by themselves (1, 1 and 2
  requests; reported by the sessions). A question about the code started none.
- `mentoro-review` ran in a context of its own. It only gets the line it is started with, so
  another site address or a decision already taken has to be in it.
- Claude cannot start `mentoro-studio`: the call is refused. `session.js` shows that a person can,
  and that the hook then stops publishing and lets submitting pass.
- A hook added to a skill while a session is running had no effect in it. Start a new session after
  changing the head of a skill.
- Whole way with a guide, a template and an example: research and draft, independent
  review (two passed, the example needed a correction and passed the second time), saved in both
  languages, submitted, not public. The last step ran the helper in the local browser of `tab.js`.

### Not tested

- Submitting through Claude in Chrome in the real Studio. Saving one example as a draft worked there on
  29 December 2026. How to try it:
  [`docs/EDITORIAL_SKILLS.md`](../../docs/EDITORIAL_SKILLS.md), "First transfer".
- `quick_validate.py` of the Skill Creator accepts research and editorial. For review and Studio
  it names `context`, `background`, `argument-hint`, `disable-model-invocation` and `hooks`, which
  only Claude Code knows.
