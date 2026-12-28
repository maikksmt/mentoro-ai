# content/views/seo_check.py
from __future__ import annotations

from types import SimpleNamespace
from urllib.parse import urlsplit

from django.contrib import admin
from django.contrib.auth.decorators import login_required, user_passes_test
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render

from core.seo.audit import Audit, SeoIssue, SeoResult

#: The most addresses of one run in the browser; the command ``seo_check``
#: takes the whole sitemap.
MAX_PATHS = 60

DEFAULT_PATHS = [
    f"/{language}/{area}"
    for language in ("de", "en")
    for area in (
        "", "guides/", "glossary/", "glossary/?page=2", "catalog/", "catalog/?page=2", "usecases/", "prompts/",
        "prompt-studio/", "ai-history/", "what-to-find/", "about/", "newsletter/",
    )
] + ["/accounts/login/"]


def _is_technical(user) -> bool:
    """The rule of the Django Admin: staff status plus a technical task. The
    staff flag alone does not count, authors and editors may still have it."""
    return admin.site.has_permission(SimpleNamespace(user=user))


def _path_of(line: str) -> str:
    if not line.startswith(("http://", "https://")):
        return line
    parts = urlsplit(line)
    return (parts.path or "/") + (f"?{parts.query}" if parts.query else "")


@login_required
@user_passes_test(_is_technical)
def seo_check_view(request: HttpRequest) -> HttpResponse:
    default_paths = "\n".join(DEFAULT_PATHS)
    raw = (request.POST.get("paths") or "").strip()
    with_links = bool(request.POST.get("links"))
    paths = [_path_of(line.strip()) for line in raw.splitlines() if line.strip()] if request.method == "POST" else []

    results: list[SeoResult] = []
    links_complete = True
    if paths:
        audit = Audit(host=request.get_host(), secure=request.is_secure())
        for path in paths[:MAX_PATHS]:
            try:
                results.append(audit.check(path))
            except Exception as exc:  # noqa: BLE001 - one bad path must not abort the whole batch
                results.append(SeoResult(path, 0, [SeoIssue("error", "exception", str(exc))], {}))
        audit.compare(results)
        if with_links:
            links_complete = audit.check_links(results)

    return render(request, "ops/seo_check.html", {
        "default_paths": default_paths,
        "raw_paths": raw or default_paths,
        "results": results,
        "with_links": with_links,
        "links_complete": links_complete,
        "left_out": max(0, len(paths) - MAX_PATHS),
        "max_paths": MAX_PATHS,
    })
