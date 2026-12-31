# Security checks of the dependencies

What is checked, how to run it, and what to do when a check fails.

## The checks

```bash
npm ci          # once; the npm checks need node_modules
make security   # everything below, stops at the first problem
```

| Target | Checks | Fails when |
|---|---|---|
| `make pip-check` | The installed Python packages fit together | A requirement is not met |
| `make pip-audit` | Every package in `requirements.txt`, direct or indirect, against the OSV database (osv.dev), which also has the GitHub advisories | Something is found, the audit is incomplete, or an exception has ended |
| `make npm-audit` | Every npm package, build tools included, every severity | Something is found or the registry gives no answer |
| `make vendor-check` | `static/tinymce` is the TinyMCE of `package.json` | A file differs |
| `make bandit` | Our own code without the tests | Anything is found. A reviewed line says `# nosec <id>  # reason` |

GitHub runs them for every pull request to `dev` and `main`, after every merge to
`main` and every Monday (`.github/workflows/security.yml`), and also checks that
`requirements.txt` belongs to `requirements.in`. This is a workflow of its own:
the deployment waits for `CI` only, so a vulnerability that became known
overnight is reported but does not hold back an urgent release.

## Third-party files outside the package lists

| What | Version | Where from | Noticed by |
|---|---|---|---|
| TinyMCE | 8.12.0 | `static/tinymce`, copied from npm by `npm run vendor` | `make npm-audit` |
| German texts of TinyMCE | tinymce-i18n 26.12.21 | `static/tinymce/langs/de.js`, copied by hand | nobody, it is text only |
| htmx | 2.0.8 | `static/js/htmx.min.js`, copied from npm by hand; a test compares the checksum | `make npm-audit` (listed in `package.json` for that) |
| Rust libraries inside nh3 (ammonia, url and others) | as built into nh3 0.3.8 | the wheel from PyPI, unchanged | **by hand**, once a month: `make pip-audit` only knows nh3 itself. What to look at: [RICHTEXT.md](RICHTEXT.md#the-libraries-inside-nh3) |
| Klaro | 0.7.22 | `static/js/klaro/klaro.js`, copied from cdn.kiprotect.com by hand; a test compares the checksum | **by hand**: its npm package brings about 100 build tools |
| Google Tag Manager | always the newest | googletagmanager.com, no checksum possible | cannot be checked |
| jQuery, Select2, XRegExp | with Django | Django Admin | Django's own security releases |
| Dropzone 5.9.3, core-js 3.9.0, Mediator | with django-filer | Django Admin, media library | **by hand**, with updates of django-filer |
| Tailwind program for macOS | `assets/css/tailwindcss` | not used by the build, but the build reads class names from it | see below |
| Bootstrap 3.4.1 | with Django REST framework | not used by any page; the API is not mounted | see below |

Bootstrap 3 gets no updates any more (CVE-2024-6485, CVE-2025-1647). Before
`api/` is mounted in `mentoroai/urls.py`, set `DEFAULT_RENDERER_CLASSES` to JSON
only: then nothing ever loads it.

The Tailwind program for macOS is an old copy. `npm run build` does not start it,
but reads it like a source file and adds about 540 class names found in it to
`static/css/output.css`. No template uses them; stored texts might. Before
deleting it, look for such classes in the texts of the live database.

Changing the version of htmx or Klaro needs a new checksum:
`curl -s <address> | openssl dgst -sha384 -binary | base64`.

## Updating

**Python:** change the version in `requirements.in`, then `make pip-compile`.
For an indirect package: `pip-compile --no-strip-extras --upgrade-package <name>
--output-file=requirements.txt requirements.in`. Never edit `requirements.txt`
by hand. Install with `pip-sync requirements.txt`; `pip install -r` leaves removed
packages behind.

**npm:** `npm install --save-dev --save-exact <name>@<version>`, then
`npm run build`. After TinyMCE also `npm run vendor`. Never `npm audit fix --force`.

## Exceptions

A vulnerability without a fixed version can be accepted in
`scripts/audit_exceptions.toml`: package, id, reason and a date. Only the
maintainer decides that. The check fails after the date, as soon as a fixed
version exists, and when the entry is not needed any more. npm has no exceptions.
