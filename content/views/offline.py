"""
The page people see on public addresses while they have no connection.

A service worker keeps the two help pages rendered here, and nothing else: no page they
visited, no answer of the server. See docs/OFFLINE.md.
"""
from __future__ import annotations

import hashlib
import json
import re
from functools import cache

from django.conf import settings
from django.http import HttpResponse
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.translation import get_language, override
from django.views.decorators.cache import cache_control
from django.views.decorators.http import require_GET

#: The areas of the public site the worker answers for while offline, below
#: ``/de/`` and ``/en/``. Whatever is not named here it never touches: accounts, newsletter,
#: Studio, Prompt Studio, admin, forms and scripts.
AREAS = ("guides", "usecases", "prompts", "catalog", "glossary", "ai-history", "what-to-find", "about", "legal", "search")


def is_public(path: str) -> bool:
    """The same rule as in the worker. Other pages do not even register it."""
    languages = "|".join(code for code, _name in settings.LANGUAGES)
    return re.fullmatch(rf"/(?:(?:{languages})/(?:(?:{'|'.join(AREAS)})(?:/.*)?)?)?", path) is not None


@cache
def _page(language: str) -> str:
    """The same for everyone, so it is rendered without the request."""
    with override(language):
        return render_to_string("offline.html", {"LANGUAGE_CODE": language})


@require_GET
@cache_control(public=True, no_cache=True)
def offline_view(request):
    response = HttpResponse(_page(get_language()))
    response["X-Robots-Tag"] = "noindex"
    return response


def _addresses() -> dict[str, str]:
    addresses = {}
    for code, _name in settings.LANGUAGES:
        with override(code):
            addresses[code] = reverse("offline")
    return addresses


@cache
def _worker(enabled: bool) -> str:
    # A changed help page changes the script, and that is how browsers notice.
    pages = _addresses()
    version = hashlib.sha256("".join(_page(code) for code in pages).encode()).hexdigest()[:12]
    return render_to_string("service-worker.js", {
        "enabled": enabled,
        "config": json.dumps({"version": version, "pages": pages, "areas": AREAS, "fallback": settings.LANGUAGE_CODE}),
    })


@require_GET
@cache_control(public=True, no_cache=True)
def service_worker_view(request):
    """At the root, because a worker is only allowed to answer for addresses below its own."""
    return HttpResponse(_worker(settings.OFFLINE_HELP), content_type="text/javascript; charset=utf-8")
