# Without a connection

Whoever opens a public page while offline sees a page of MentoroAI that says so, in the
language of the address, with a button to try again. It is no app and no archive: content is
only available online.

## How it works

| Part | File |
|---|---|
| Help page, everything in one file | `templates/offline.html` at `/de/offline/` and `/en/offline/` |
| Service worker at `/service-worker.js` | `templates/service-worker.js`, `content/views/offline.py` |
| Registration, after the page has loaded, only on pages of these areas | `static/js/site.js`, `content/templatetags/offline.py` |

The worker keeps the two help pages in the browser's Cache Storage. It never writes anything
else there. They are rendered without the request and fetched without cookies, so they are the same for
everyone.

It answers only when all of this is true:

- the browser opens a page (`GET`, `mode: navigate`), not a script, picture or form
- the address is `/`, `/de/`, `/en/` or below one of the areas in `AREAS`: guides, practical
  examples, prompt templates, tools, glossary, history of AI, "What to find", "About", legal pages, search
- no answer came. A 404, 410 or 500 is an answer and is shown as it is

It does not touch accounts, sign-in, newsletter, Studio, admin and the Prompt Studio, not even to
pass them on. A new public area has to be added to `AREAS`; what is not named there is left alone.

## Updates

The name of the cache contains a checksum of the help pages. If one changes, the script changes, the
browser fetches it on the next visit (`no-cache`, `updateViaCache: 'none'`), stores the new pages
and deletes older caches beginning with `mentoroai-offline-`. If storing fails, the old version stays.

## Switching it off

`DJANGO_OFFLINE_HELP=0` and a restart. The script then only removes itself and its caches. Do not delete the
route instead: browsers that already have the worker would keep it.

## On the server

nginx has to pass `/service-worker.js` on to Django like any page and must not add a long
`Cache-Control`. The Content Security Policy needs `'self'` for scripts, which it has.
