# Contributing to MentoroAI

Thank you for your interest in contributing to **MentoroAI**.  
This document explains the contribution process, quality standards, and legal framework.

---

## Overview

MentoroAI is a public, open-source Django project.  
Contributions in the form of bug reports, improvements, documentation, or code are welcome.  
Please read this guide before submitting a pull request.

---

## Code of Conduct

We expect respectful and professional communication.  
Discrimination, personal attacks, or abusive language will not be tolerated.  
Constructive criticism is welcome and should include actionable suggestions.

---

## Development Environment

Minimum requirements:

- Python 3.12
- Django 5.x
- Node.js and npm (for frontend builds with TailwindCSS/DaisyUI)
- Git

Setup example:

```bash
git clone https://github.com/maikksmt/mentoro-ai.git
cd mentoroai
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
npm install
python manage.py migrate
python manage.py runserver
```

Frontend development (optional):

```bash
npm run dev
```

---

## Code Quality & Style

- Python: Follow **PEP 8**, include type hints when possible
- Formatting: e.g. **black** and **ruff**
- Tests: Required for all new features and bug fixes
- Security: Never commit secrets or `.env` files
- Accessibility and performance should always be considered for templates and CSS changes

### Design

[`DESIGN.md`](DESIGN.md) is binding for everything people see, for people and for AI agents
alike. In short:

- values come from `assets/css/tokens.json`, never as a number or colour of your own
  ([`docs/DESIGN_TOKENS.md`](docs/DESIGN_TOKENS.md))
- use what exists before you build something new; what needs the owner's approval is listed in
  section 10 of `DESIGN.md`
- never change the logo, the area icons or the font files
- after a change to styles or templates: `npm run build` and commit `static/css/output.css`
- check in both languages and themes, at 320 pixels, with text twice as large and with the keyboard

Commit message examples:

```
fix(prompts): correct breadcrumbs
feat(studio): show missing translations in lists
```

---

## Branch Strategy & Pull Requests

- Main branches: `main` (stable) and `dev` (active)
- Create feature branches from `dev`: `feature/<short-description>`
- Open pull requests against `dev`
- Describe motivation, changes, and migration steps in PR description
- Link related issues

Review checklist:

- No regressions; all tests must pass
- Clean structure, meaningful commits, proper documentation
- External dependencies must be license-compatible

---

## Editorial Content Contributions

- Use clear, neutral, and precise language
- Always cite external sources and data
- Do not include copyrighted material without permission

### Where content is created and edited

All editorial work happens in **MentoroAI Studio** (`/en/studio/`,
`/de/studio/`), for every role including admins and superusers: guides, prompts
and practical examples with their translations, reviews, publishing and
version history, plus tools, pricing, affiliate data, categories, tags, glossary
and images.

The **Django Admin** is reserved for technical administration (users, groups,
accounts, newsletter, scheduled tasks). Authors and editors have no access to it.

If you are contributing code:

- do not register editorial, catalogue, glossary or media models in the Django
  Admin;
- ask `core/authz.py` for permissions and `core/editorial_workflow.py` for
  workflow actions instead of writing a second check or transition;
- never let a view, template, sitemap, feed or search result read draft fields
  for the public.

Architecture, role matrix and rollout are described in
[`docs/STUDIO.md`](docs/STUDIO.md). New public pages and texts follow
[`docs/SEO_GEO.md`](docs/SEO_GEO.md); how content is classified and
connected is in [`docs/INFORMATION_ARCHITECTURE.md`](docs/INFORMATION_ARCHITECTURE.md).

---

## License & Contributor Agreement

MentoroAI is licensed under the **GNU General Public License v3 (or later)**.  
By submitting a pull request, you agree that your contribution will be released under GPLv3+.  
Ensure you hold the necessary rights to your work.

The logo and the other brand assets are **not** under the GPL, and own illustrations are under CC BY 4.0. An
illustration you contribute is released under CC BY 4.0 as well. Say if an AI made it or helped, and which
one. Every new picture, icon, font or copied piece of software needs a known creator and a clear licence, and
a line in [`docs/BRAND_ASSETS_LICENSE.md`](docs/BRAND_ASSETS_LICENSE.md),
[`docs/AI_HISTORY_ASSETS.md`](docs/AI_HISTORY_ASSETS.md) or
[`docs/THIRD_PARTY_NOTICES.md`](docs/THIRD_PARTY_NOTICES.md).

More details: see `LICENSE.txt`.

---

## Security Policy

- Report vulnerabilities privately to the maintainer
- Do not include secrets, API keys, or tokens in pull requests

---

## Contact

- Maintainer: Maik Kusmat
- Email: contact@mentoro-ai.com

---

## 🙏 Thank You

Your contribution helps make **MentoroAI** better  
and supports open access to reliable AI knowledge.

> _“Open knowledge for everyone who wants to learn and understand.”_
