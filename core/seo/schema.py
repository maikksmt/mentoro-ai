"""
Structured data (schema.org) that several kinds of pages share.

The publisher and the website are described once per page and have a fixed
``@id``; everything else refers to them by it. Only what a visitor can see on the
page belongs here: no ratings, qualifications or dates that the page does not
show. See docs/SEO_GEO.md.

GPL-3.0-or-later, with additional terms under its section 7 (c) and (e): docs/BRAND_ASSETS_LICENSE.md
"""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from django.conf import settings
from django.templatetags.static import static
from django.urls import reverse
from django.utils.translation import gettext as _

from .utils import absolute_url

CONTEXT = "https://schema.org"


def _site_id(name: str) -> str:
    return absolute_url(f"/#{name}")


def publisher() -> dict[str, str]:
    return {"@id": _site_id("organization")}


def website() -> dict[str, str]:
    return {"@id": _site_id("website")}


def site_graph(crumbs: Iterable[tuple[str, str]] | None = None) -> dict[str, Any]:
    """Publisher and website, and the breadcrumbs as the page shows them."""
    graph: list[dict[str, Any]] = [
        {
            "@type": "Organization",
            **publisher(),
            "name": settings.SITE_NAME,
            "url": absolute_url("/"),
            "logo": {
                "@type": "ImageObject",
                "url": absolute_url(static("img/logo-512.png")),
                "width": 512,
                "height": 512,
            },
            "email": settings.SITE_CONTACT_EMAIL,
            "publishingPrinciples": absolute_url(reverse("about")),
            "sameAs": [settings.SITE_REPOSITORY_URL],
        },
        {
            "@type": "WebSite",
            **website(),
            "name": settings.SITE_NAME,
            "url": absolute_url("/"),
            "inLanguage": [code for code, _name in settings.LANGUAGES],
            "publisher": publisher(),
        },
    ]
    if crumbs:
        trail = [(_("Start"), reverse("content:home")), *crumbs]
        graph.append({
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": position, "name": str(name), "item": absolute_url(url)}
                for position, (name, url) in enumerate(trail, start=1)
            ],
        })
    return {"@context": CONTEXT, "@graph": graph}


def dates(obj) -> dict[str, str]:
    """The two dates that ``partials/_detail_meta.html`` shows."""
    published = getattr(obj, "published_at", None)
    if not published:
        return {}
    modified = getattr(obj, "public_updated_at", None)
    return {
        "datePublished": published.isoformat(),
        "dateModified": max(published, modified or published).isoformat(),
    }


def person(name: str | None) -> dict[str, Any]:
    """The author of a page, or nothing where the page names none."""
    return {"author": {"@type": "Person", "name": name}} if name else {}


def article(obj, *, title: str, description: str, url: str, language: str, author: str | None) -> dict[str, Any]:
    return {
        "@context": CONTEXT,
        "@type": "Article",
        "@id": f"{url}#article",
        "headline": title,
        "description": description,
        "url": url,
        "inLanguage": language,
        "mainEntityOfPage": url,
        "isPartOf": website(),
        "publisher": publisher(),
        **person(author),
        **dates(obj),
    }


def collection(
    *, title: str, description: str, url: str, language: str, items: Iterable[tuple[str, str]] = (), start: int = 1,
) -> dict[str, Any]:
    """An overview page with the entries it lists, as pairs of name and address."""
    listed = [
        {"@type": "ListItem", "position": position, "name": str(name), "url": absolute_url(address)}
        for position, (name, address) in enumerate(items, start=start)
    ]
    return {
        "@context": CONTEXT,
        "@type": "CollectionPage",
        "@id": f"{url}#webpage",
        "name": title,
        "description": description,
        "url": url,
        "inLanguage": language,
        "isPartOf": website(),
        **({"mainEntity": {"@type": "ItemList", "itemListElement": listed}} if listed else {}),
    }


def about(*, title: str, description: str, url: str, language: str) -> dict[str, Any]:
    """The page about the publisher itself."""
    return {
        "@context": CONTEXT,
        "@type": "AboutPage",
        "@id": f"{url}#webpage",
        "name": title,
        "description": description,
        "url": url,
        "inLanguage": language,
        "isPartOf": website(),
        "mainEntity": publisher(),
    }
