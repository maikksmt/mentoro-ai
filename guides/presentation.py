"""
Beta 11.4: the explicit rendering contract for the public guide detail
template, plus the saved-draft context the admin preview renders through it.

Why this module exists
----------------------
``templates/guides/guide_detail.html`` used to resolve its section and item
values by calling model methods straight from the template
(``section.display_title``, ``item.get_title()``, ...). Those methods are
snapshot-first (``GuideSection.get_display_value()`` prefers ``live_i18n``)
and Parler-fallback-prone (``GuideItem.title`` is a translated-field
descriptor with ``use_fallback=True``). That is exactly right for the public
page, but it makes a *saved-draft* preview impossible without either a
global "preview mode" inside the model methods or a hidden data-source
switch on the active language - both explicitly ruled out.

So the two data sources are separated here instead, as two plain functions
over one shared template contract:

* :func:`public_display_sections` - the published/live source. It calls the
  very same model methods the template called inline before, over the very
  same prefetched querysets, so the rendered public DOM is unchanged.
* :func:`draft_display_sections` / :func:`build_draft_guide_context` - the
  saved-draft source. It reads the stored translation rows for one
  explicitly requested language and never consults ``live_i18n``,
  ``get_display_value()`` or any cross-language fallback.

The public view never sees a preview flag, and the preview never runs
through the public visibility queryset.
"""
from __future__ import annotations

from dataclasses import dataclass

from django.urls import reverse
from django.utils.translation import get_language
from django.utils.translation import gettext as _

from catalog.models import Tool
from core.editorial_preview import build_preview_seo_meta, has_saved_translation
from core.projections import NO_PUBLIC_URL, public_content_url
from core.retired import is_retired
from core.seo.utils import seo_description
from core.services import related_guides, to_teaser_item

from .models import GuideItem


@dataclass(frozen=True)
class GuideItemView:
    """One already-resolved guide item, as the detail template consumes it."""

    url: str
    title: str
    kind: str
    teaser: str


@dataclass(frozen=True)
class GuideSectionView:
    """One already-resolved guide section, as the detail template consumes it."""

    title: str
    body: str
    items: tuple[GuideItemView, ...]


def _link_url(item: GuideItem, language_code: str) -> str | None:
    """
    Where an item leads, or None if visitors could not open it.

    A linked page can be archived, withdrawn or deleted, or not be published
    in this language, long after the guide was. Such a link is left out
    instead of leading nowhere or giving away a draft's address. The same goes
    for a page whose content type is no longer offered.
    """
    if item.url:
        return item.url
    if not (item.content_type_id and item.object_id):
        return "#"
    model = item.content_type.model_class()
    if is_retired(model):
        return None
    if model is Tool:
        target = Tool.objects.public().filter(pk=item.object_id).first()
        return target.get_absolute_url() if target else None
    target = model.objects.visible_in_language(language_code).filter(pk=item.object_id).first()
    if target is None:
        return None
    url = public_content_url(target, language_code=language_code)
    return None if url == NO_PUBLIC_URL else url


def public_display_sections(guide) -> list[GuideSectionView]:
    """
    Published/live sections for the public detail page.

    A guide published since ``live_structure`` exists is served from that
    snapshot. The rest of this docstring describes the fallback for older ones.

    Deliberately a 1:1 lift of what ``guide_detail.html`` evaluated inline
    before Beta 11.4: the same ``guide.sections.all()`` /
    ``section.items.all()`` prefetch caches (so no extra queries and the same
    ordering and language filtering), the same snapshot-first
    ``display_title``/``display_body``, the same ``is_published`` item gate,
    and the same ``get_url``/``get_title``/``get_teaser`` accessors. Values
    are passed through untouched - including ``None`` - so the rendered
    output stays byte-identical.

    Must be called with the request's language active, exactly as the
    template rendering is; the model methods below read ``get_language()``.
    """
    snapshot = (guide.live_structure or {}).get("sections")
    if snapshot is not None:
        return _sections_from_snapshot(snapshot, get_language())

    sections: list[GuideSectionView] = []
    for section in guide.sections.all():
        items = tuple(
            GuideItemView(url=url, title=item.title or "", kind=item.kind, teaser=item.teaser or "")
            for item in section.items.all()
            if item.is_published and (url := _link_url(item, get_language())) is not None
        )
        sections.append(
            GuideSectionView(
                title=section.display_title,
                body=section.display_body,
                items=items,
            )
        )
    return sections


def _sections_from_snapshot(snapshot: list, language_code: str) -> list[GuideSectionView]:
    """
    Published sections in published order (see :mod:`core.live_structure`).

    Same rule as everywhere else on the public site: what has no published text
    in this language is left out, never shown in another language. Only the
    link target is resolved at render time, because the linked page keeps its
    own public URL.
    """
    sections: list[GuideSectionView] = []
    for entry in snapshot:
        text = entry["i18n"].get(language_code)
        if text is None:
            continue
        items = []
        for data in entry["items"]:
            item_text = data["i18n"].get(language_code)
            if item_text is None:
                continue
            url = _link_url(
                GuideItem(
                    content_type_id=data["content_type"], object_id=data["object_id"], url=data["url"]
                ),
                language_code,
            )
            if url is None:
                continue
            items.append(
                GuideItemView(
                    url=url,
                    title=item_text["title"],
                    kind=data["kind"],
                    teaser=item_text["teaser"],
                )
            )
        sections.append(
            GuideSectionView(title=text["title"], body=text["body"], items=tuple(items))
        )
    return sections


def draft_display_sections(guide, language_code: str) -> list[GuideSectionView]:
    """
    Saved-draft sections for the preview, in one explicit language.

    Reads the stored translation rows directly - never ``live_i18n``, never
    ``get_display_value()``, never ``any_language=True``. Ordering is the
    currently saved ``order`` (not a snapshot), and items keep the public
    ``is_published`` gate so the preview cannot show something the public
    page would hide.

    Fail-closed on language: a section or item without a stored translation
    in ``language_code`` is omitted rather than rendered from another
    language. ``set_current_language()`` is called only after
    :func:`has_saved_translation` confirmed the row exists, so the Parler
    descriptors used by ``get_title()``/``get_teaser()`` resolve that row and
    can never fall back to the ``PARLER_LANGUAGES`` fallback language.
    """
    sections: list[GuideSectionView] = []
    for section in guide.sections.order_by("order", "id"):
        if not has_saved_translation(section, language_code):
            continue
        section.set_current_language(language_code)

        items: list[GuideItemView] = []
        for item in section.items.filter(is_published=True).order_by("order", "id"):
            if not has_saved_translation(item, language_code):
                continue
            url = _link_url(item, language_code)
            if url is None:
                continue
            item.set_current_language(language_code)
            items.append(
                GuideItemView(
                    url=url,
                    title=item.get_title(),
                    kind=item.kind,
                    teaser=item.get_teaser(),
                )
            )

        sections.append(
            GuideSectionView(
                title=_draft_translation_value(section, "title", language_code),
                body=_draft_translation_value(section, "body", language_code),
                items=tuple(items),
            )
        )
    return sections


def _draft_translation_value(obj, field: str, language_code: str) -> str:
    """Stored translation value for exactly ``language_code``, or ``""``."""
    return (
        obj.safe_translation_getter(
            field, language_code=language_code, any_language=False
        )
        or ""
    )


def build_draft_guide_context(guide, language_code: str) -> dict:
    """
    Full context for rendering a saved guide draft through the real public
    detail template.

    Must be called inside ``translation.override(language_code)`` so that
    ``{% trans %}``, ``reverse()`` and the related-content lookups all resolve
    in the previewed language rather than the editor's ambient one.

    Related content deliberately reuses the ordinary public helpers: they run
    against ``visible_in_language()`` and the live-revision-safe teaser
    values, so the preview's "Related Guides" block shows public data only
    and cannot surface anyone else's draft.

    The SEO object is intentionally minimal: ``noindex,nofollow`` plus an
    empty canonical, no alternates and no JSON-LD. That keeps the preview URL
    out of canonical links, hreflang and structured data, and avoids
    advertising a public URL for a guide that may never have been published.
    """
    title = _draft_translation_value(guide, "title", language_code)
    intro = _draft_translation_value(guide, "intro", language_code)
    body = _draft_translation_value(guide, "body", language_code)

    related = related_guides(guide, limit=3, language_code=language_code)

    return {
        "object": guide,
        "display_title": title,
        "display_intro": intro,
        "display_body": body,
        "display_sections": draft_display_sections(guide, language_code),
        "related_guides": [
            to_teaser_item(g, "guide", language_code=language_code) for g in related
        ],
        "crumbs": [
            (_("Guides"), reverse("guides:list")),
            (title, ""),
        ],
        "seo": build_preview_seo_meta(
            title=title,
            description=seo_description(intro or body or title),
        ),
        "is_preview": True,
        "preview_language": language_code,
    }
