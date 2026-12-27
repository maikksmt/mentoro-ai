"""The saved-draft context for previewing a comparison (see
``guides/presentation.py`` for the shared rationale)."""
from __future__ import annotations

from django.urls import reverse
from django.utils.translation import gettext as _t

from core.editorial_preview import build_preview_seo_meta
from core.seo.utils import seo_text
from core.services import related_comparisons, to_teaser_item

from .models import Comparison
from .presentation import draft_tool_entries


def _draft_translation_value(obj, field: str, language_code: str) -> str:
    """Stored translation value for exactly ``language_code``, or ``""``."""
    return (
        obj.safe_translation_getter(field, language_code=language_code, any_language=False)
        or ""
    )


def build_comparison_draft_preview_context(comparison: Comparison, language_code: str) -> dict:
    """
    Full context for rendering a saved comparison draft through the real
    public detail template.

    Lives here rather than in ``compare/presentation.py`` because it needs
    ``core.services``, which itself imports that module.

    Must be called inside ``translation.override(language_code)`` so that
    ``{% trans %}``, ``reverse()`` and the related-content lookup all
    resolve in the previewed language rather than the editor's ambient one.

    Parent values come from the comparison's own stored translation for
    ``language_code`` only - never ``live_i18n``, never
    ``display_title``/``display_intro``/``display_body`` (those are
    snapshot-first by design, see ``Comparison.get_display_value()``).
    Entries come from ``draft_tool_entries()`` - the currently saved
    ``ComparisonToolEntry`` rows, never ``live_entries``.

    Related content deliberately reuses ``related_comparisons()`` unchanged:
    it ranks the *source* by its own live tool snapshot (Beta 11.9E), so a
    draft tool swap being previewed here has exactly as much effect on the
    related ranking as it already has on the public page - none, until
    republished. Candidates are drawn from ``visible_in_language()`` and
    rendered through the same live-revision-safe teaser values the public
    page uses, so the preview's related block can never surface anyone
    else's draft.

    The SEO object is intentionally minimal (``build_preview_seo_meta()``):
    ``noindex,nofollow``, empty canonical, no alternates, no JSON-LD - the
    preview URL never enters canonical links, hreflang or structured data.
    """
    title = _draft_translation_value(comparison, "title", language_code)
    intro = _draft_translation_value(comparison, "intro", language_code)
    body = _draft_translation_value(comparison, "body", language_code)

    entries = draft_tool_entries(comparison, language_code)
    related = related_comparisons(comparison, limit=3, language_code=language_code)

    return {
        "object": comparison,
        "display_title": title,
        "display_intro": intro,
        "display_body": body,
        "tool_entries": entries,
        "tools_list": [entry.tool for entry in entries],
        "related_comparisons": [
            to_teaser_item(c, "comparison", language_code=language_code) for c in related
        ],
        "crumbs": [
            (_t("Comparisons"), reverse("compare:index")),
            (title, ""),
        ],
        "seo": build_preview_seo_meta(
            title=title,
            description=seo_text(intro or body or title)[:155],
        ),
        "is_preview": True,
        "preview_language": language_code,
    }
