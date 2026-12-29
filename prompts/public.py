"""
Which published prompts belong to an address or to a tool.

Everything here reads the published state: language versions through
``visible_in_language()``, tools through ``Tool.objects.public()`` and the
assignment of tools through ``live_structure``. The current relation
``Prompt.tools`` can already belong to an unpublished draft.
"""
from __future__ import annotations

from django.db.models import Q, QuerySet

from catalog.models import Tool
from core.live_structure import live_relation_sets, public_tools
from core.models.editorial import EditorialWorkflowMixin

from .models import Prompt


def resolve_by_slug(qs: QuerySet[Prompt], slug: str, language_code: str) -> Prompt | None:
    """
    Beta 8.11: mirrors guides/views.py::_resolve_guide_by_slug() - once a
    prompt has a live_i18n snapshot for language_code, that snapshot's slug
    is the SOLE public slug for that language; the current (possibly
    draft-in-progress) translation slug is not tried at all. Without this,
    a prompt mid-revision immediately exposed its new, unpublished slug the
    moment an editor changed it, independent of publish status - confirmed
    via reproduction in prompts/tests/test_draft_slug_leak.py.

    A narrow backward-compatibility fallback to the current translation's
    public_slug/slug applies ONLY to prompts that are strictly `published`
    AND have no live_i18n entry for this language at all (a historical
    record predating the live-snapshot mechanism). Review/approved prompts
    without a live snapshot for this language are excluded from that
    fallback - visible_in_language() already requires a genuine live
    revision for those statuses.

    Language matching is scoped throughout (translations__language_code=
    language_code), so a bilingual prompt's slug in the other language can
    never resolve under this prefix either.
    """
    live_match = (
        qs.filter(
            Q(**{f"live_i18n__{language_code}__public_slug": slug})
            | Q(**{f"live_i18n__{language_code}__slug": slug})
        )
        .distinct()
        .first()
    )
    if live_match:
        return live_match

    compat_qs = (
        qs.filter(status=EditorialWorkflowMixin.STATUS_PUBLISHED)
        .exclude(live_i18n__has_key=language_code)
    )
    return (
        compat_qs.filter(
            Q(translations__language_code=language_code, translations__public_slug=slug)
            | Q(translations__language_code=language_code, translations__slug=slug)
        )
        .distinct()
        .first()
    )


def recommended_tools(prompt: Prompt) -> list[Tool]:
    """The tools a visitor sees as suitable. Whether a tool takes prompts is a
    fact about the tool and counts at once, also for a template published before."""
    return [tool for tool in public_tools(prompt) if not tool.takes_no_prompts]


#: Newest first, with a unique last criterion: two prompts published in the
#: same moment keep their order on every page and with every request.
PUBLIC_ORDER = ("-published_at", "-updated_at", "-pk")


def prompts_for_tool(tool: Tool, language_code: str) -> QuerySet[Prompt]:
    """Published prompts in ``language_code`` recommended for ``tool``, each once."""
    visible = Prompt.objects.visible_in_language(language_code)
    if tool.takes_no_prompts:
        return visible.none()
    matching = [pk for pk, tool_ids in live_relation_sets(visible, "tools").items() if tool.pk in tool_ids]
    return visible.filter(pk__in=matching).order_by(*PUBLIC_ORDER)


def tools_with_prompts(language_code: str) -> list[Tool]:
    """Public tools with at least one published prompt in ``language_code``, by name."""
    visible = Prompt.objects.visible_in_language(language_code)
    used = set().union(*live_relation_sets(visible, "tools").values())
    tools = Tool.objects.public().for_prompts().language(language_code).filter(pk__in=used).prefetch_related("translations")
    return sorted(tools, key=lambda tool: (tool.name.casefold(), tool.pk))
