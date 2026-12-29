"""
Checks public pages the way a search engine sees them.

The pages are requested from this installation without anybody being signed in.
Used by the page ``/ops/seo-check/`` for a few addresses and by the command
``seo_check`` for the whole sitemap. An error keeps a page out of the search or
sends a reader to nowhere, a warning is worth a look, a note is only one:
lengths are what search engines tend to show, not rules (docs/SEO_GEO.md).
"""
from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urljoin, urlsplit

from django.conf import settings
from django.test import Client
from django.utils.translation import gettext as _
from django.utils.translation import override
from lxml import html as lxml_html

from .utils import absolute_url

#: Longer texts are cut off in most results.
TITLE_SHOWN = 60
DESCRIPTION_SHOWN = 160
#: The most link targets one audit requests.
MAX_LINKS = 300


@dataclass
class SeoIssue:
    level: str  # "info" | "warn" | "error"
    field: str
    msg: str


def _nothing_extracted() -> dict[str, Any]:
    return {"title": "", "description": "", "canonical": "", "og_image": "", "hreflang": []}


@dataclass
class SeoResult:
    path: str
    status_code: int
    issues: list[SeoIssue] = field(default_factory=list)
    extracted: dict[str, Any] = field(default_factory=_nothing_extracted)

    @property
    def is_indexable(self) -> bool:
        return self.status_code == 200 and "noindex" not in self.extracted.get("robots", "")

    def add(self, level: str, name: str, message: str) -> None:
        self.issues.append(SeoIssue(level, name, message))


@dataclass
class _Page:
    status: int
    tree: Any
    robots_header: str = ""

    def first(self, xpath: str) -> str | None:
        found = self.tree.xpath(xpath) if self.tree is not None else []
        return " ".join(str(found[0]).split()) if found else None

    @property
    def alternates(self) -> dict[str, str]:
        if self.tree is None:
            return {}
        return {link.get("hreflang"): link.get("href", "") for link in self.tree.xpath("//link[@rel='alternate'][@hreflang]")}


def sitemap_paths() -> list[str]:
    """Every address of the sitemaps, without the domain."""
    from mentoroai.urls import sitemaps

    paths = []
    for language, _name in settings.LANGUAGES:
        with override(language):
            for sitemap_class in sitemaps.values():
                sitemap = sitemap_class()
                paths += [sitemap.location(item) for item in sitemap.items()]
    return paths


class Audit:
    """One run. Pages are requested once, however often others point to them."""

    def __init__(self, *, host: str, secure: bool = True):
        self._client = Client()
        self._options = {"secure": secure, "HTTP_HOST": host}
        self._own = {urlsplit(settings.SITE_URL).netloc, host}
        self._pages: dict[str, _Page] = {}
        self._sitemap: set[str] | None = None

    # ---- requests -------------------------------------------------------

    def _page(self, path: str) -> _Page:
        if path not in self._pages:
            response = self._client.get(path, follow=True, **self._options)
            is_page = response.headers.get("Content-Type", "").startswith("text/html")
            content = response.content if is_page and not getattr(response, "streaming", False) else b""
            self._pages[path] = _Page(
                response.status_code,
                lxml_html.fromstring(content.decode("utf-8", "ignore")) if content.strip() else None,
                response.headers.get("X-Robots-Tag", ""),
            )
        return self._pages[path]

    def _local(self, url: str) -> str | None:
        """The path of an address on this website, or None."""
        parts = urlsplit(url)
        if parts.netloc not in self._own:
            return None
        return (parts.path or "/") + (f"?{parts.query}" if parts.query else "")

    @property
    def sitemap(self) -> set[str]:
        if self._sitemap is None:
            self._sitemap = set(sitemap_paths())
        return self._sitemap

    # ---- one page -------------------------------------------------------

    def check(self, path: str) -> SeoResult:
        page = self._page(path)
        result = SeoResult(path, page.status)
        if page.status != 200:
            result.add("error", "status", _("HTTP %(status)s instead of 200") % {"status": page.status})
            return result
        result.extracted["robots"] = ", ".join(
            filter(None, (page.first("//meta[@name='robots']/@content"), page.robots_header))
        ).lower()
        self._check_texts(page, result)
        self._check_canonical(page, result)
        self._check_languages(page, result)
        self._check_structured_data(page, result)
        self._check_sitemap(result)
        return result

    def _check_texts(self, page: _Page, result: SeoResult) -> None:
        title = page.first("//title/text()")
        if not title:
            result.add("error", "title", _("is missing"))
        else:
            result.extracted["title"] = title
            if len(title) < 10:
                result.add("warn", "title", _("says little (%(count)d characters)") % {"count": len(title)})
            elif len(title) > TITLE_SHOWN:
                result.add("info", "title", _("may be cut off (%(count)d characters)") % {"count": len(title)})

        description = page.first("//meta[@name='description']/@content")
        if not description:
            result.add("error", "description", _("is missing"))
        else:
            result.extracted["description"] = description
            if len(description) > DESCRIPTION_SHOWN:
                result.add("info", "description", _("may be cut off (%(count)d characters)") % {"count": len(description)})

        headings = len(page.tree.xpath("//h1")) if page.tree is not None else 0
        if headings != 1:
            result.add("warn", "h1", _("%(count)d main headings instead of one") % {"count": headings})

        image = page.first("//meta[@property='og:image']/@content")
        result.extracted["og_image"] = image or ""
        if not image:
            result.add("warn", "og:image", _("is missing"))
        elif not urlsplit(image).netloc:
            result.add("warn", "og:image", _("is no complete address"))

    def _check_canonical(self, page: _Page, result: SeoResult) -> None:
        canonical = page.first("//link[@rel='canonical']/@href")
        if not canonical:
            result.add("error", "canonical", _("is missing"))
            return
        result.extracted["canonical"] = canonical
        if not urlsplit(canonical).netloc:
            result.add("warn", "canonical", _("is no complete address"))
            return
        target = self._local(canonical)
        if target is None:
            result.add("error", "canonical", _("points to another website"))
        elif result.is_indexable and target != result.path:
            level = "error" if target[:4] != result.path[:4] else "warn"
            result.add(level, "canonical", _("names another page: %(path)s") % {"path": target})

    def _check_languages(self, page: _Page, result: SeoResult) -> None:
        languages = {code for code, _name in settings.LANGUAGES}
        prefix = result.path.split("/")[1]
        language = page.first("/html/@lang")
        if prefix in languages and language != prefix:
            result.add("error", "lang", _("The page says “%(found)s”, the address “%(expected)s”.") % {
                "found": language or "", "expected": prefix,
            })
        alternates = page.alternates
        result.extracted["hreflang"] = [{"lang": code, "href": href} for code, href in alternates.items()]
        if not alternates:
            return
        if not languages & set(alternates):
            result.add("warn", "hreflang", _("names neither German nor English"))
            return
        if "x-default" not in alternates:
            result.add("warn", "hreflang", _("x-default is missing"))
        if prefix in languages and self._local(alternates.get(prefix, "")) != result.path:
            result.add("error", "hreflang", _("does not name the page itself"))
        for code in sorted((languages & set(alternates)) - {prefix}):
            target = self._local(alternates[code])
            if target is None:
                result.add("error", "hreflang", _("points to another website"))
                continue
            other = self._page(target)
            if other.status != 200:
                result.add("error", "hreflang", _("%(path)s answers %(status)s") % {"path": target, "status": other.status})
            elif self._local(other.alternates.get(prefix, "")) != result.path:
                result.add("error", "hreflang", _("%(path)s does not point back") % {"path": target})

    def _check_structured_data(self, page: _Page, result: SeoResult) -> None:
        scripts = page.tree.xpath("//script[@type='application/ld+json']") if page.tree is not None else []
        types = []
        for script in scripts:
            try:
                data = json.loads(script.text or "")
            except ValueError:
                result.add("error", "json-ld", _("is no valid JSON"))
                continue
            for node in data.get("@graph", [data]):
                types.append(node.get("@type", ""))
                url = node.get("url") if data.get("@graph") is None else None
                if url and url != result.extracted["canonical"] and result.is_indexable and "?" not in result.path:
                    result.add("warn", "json-ld", _("describes another address: %(url)s") % {"url": url})
        result.extracted["json_ld"] = types
        if result.is_indexable and not types:
            result.add("warn", "json-ld", _("is missing"))

    def _check_sitemap(self, result: SeoResult) -> None:
        listed = result.path in self.sitemap
        if listed and not result.is_indexable:
            result.add("error", "sitemap", _("lists the page although it is not to be indexed"))
        elif not listed and result.is_indexable and "page=" not in result.path:
            result.add("warn", "sitemap", _("does not list the page"))
        elif not result.is_indexable:
            result.add("info", "robots", _("The page is not to be indexed (%(value)s).") % {
                "value": result.extracted["robots"],
            })

    # ---- several pages --------------------------------------------------

    @staticmethod
    def compare(results: Iterable[SeoResult]) -> None:
        """Titles and descriptions that two pages of one language share."""
        for name in ("title", "description"):
            same = defaultdict(list)
            for result in results:
                if result.is_indexable and result.extracted.get(name):
                    same[result.path.split("/")[1], result.extracted[name]].append(result)
            for group in same.values():
                for result in group if len(group) > 1 else ():
                    other = next(row.path for row in group if row is not result)
                    result.add("warn", name, _("is the same as on %(path)s") % {"path": other})

    def check_links(self, results: Iterable[SeoResult], limit: int | None = MAX_LINKS) -> bool:
        """Links of the checked pages that lead nowhere. False: there were more
        than ``limit``, which keeps a request short; ``None`` follows all."""
        sources = defaultdict(list)
        for result in results:
            page = self._pages.get(result.path)
            if page is None or page.status != 200 or page.tree is None:
                continue
            for href in dict.fromkeys(page.tree.xpath("//a/@href")):
                if href.startswith(("mailto:", "tel:", "javascript:", "#")):
                    continue
                target = self._local(urljoin(absolute_url(result.path), href.split("#")[0]))
                if target and not target.startswith(("/media/", "/static/")):
                    sources[target].append(result)
        for target in list(sources)[:limit]:
            status = self._page(target).status
            if status != 200:
                for result in sources[target]:
                    result.add("error", "links", _("%(path)s answers %(status)s") % {"path": target, "status": status})
        return limit is None or len(sources) <= limit
