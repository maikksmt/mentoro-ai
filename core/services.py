from __future__ import annotations

import logging
from typing import Any

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.db.models import Count, Q, QuerySet
from django.db.models.fields.json import KeyTextTransform
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import get_language, override

from catalog.models import Category, Tool
from compare.models import Comparison
from compare.presentation import live_tool_ids_for_comparisons
from core.live_structure import live_relation_ids, live_relation_sets
from core.projections import public_content_url, public_content_value
from core.text import visible_text
from guides.models import Guide
from prompts.models import Prompt
from usecases.models import UseCase

logger = logging.getLogger(__name__)


def get_latest_items(limit: int = 6, mix: tuple[int, int, int, int] = (4, 3, 2, 1),
                      language_code: str | None = None) -> list[dict[str, Any]]:
    """
    Returns a balanced, recency-sorted mix of Guides/Prompts/UseCases/
    Comparisons based on mix; includes robust fallbacks when a type has too
    few items.

    Language handling (Beta 8.9a): all four types now use the strict,
    explicit-language visible_in_language(lang) (no cross-language fallback).
    Guide/UseCase were confirmed via empirical testing (Beta 8.9a) to leak
    EN-only content onto the DE homepage (and vice versa) under their
    previous .published manager (ambient-language active_translations()
    fallback) - the generated link did not 404, it silently rendered the
    wrong language under the active prefix. GuideQuerySet/UseCaseQuerySet's
    visible_in_language() is used here only for this homepage-teaser leak;
    GuideListView/GuideDetailView keep their existing behavior unchanged
    (UseCaseListView/UseCaseDetailView were separately hardened for their
    own, related persona-crash fix - see related_usecases()).
    """
    lang = language_code or get_language()
    g_need, p_need, u_need, c_need = mix

    # Wrapped in override(lang): to_teaser_item()'s reverse() calls resolve
    # the i18n_patterns URL prefix from Django's *ambient* active language,
    # not from an explicit parameter - this guarantees the generated links
    # match `lang` even when called with a language_code that differs from
    # whatever happens to be ambient (harmless in real request handling,
    # where the caller's language_code is always derived from get_language()
    # in the first place, but required for this function to be reliably
    # testable/reusable with an explicit language_code).
    with override(lang):
        g_qs: QuerySet = _safe_order_by_published(Guide.objects.visible_in_language(lang))
        p_qs: QuerySet = _safe_order_by_published(Prompt.objects.visible_in_language(lang))
        u_qs: QuerySet = _safe_order_by_published(UseCase.objects.visible_in_language(lang))
        c_qs: QuerySet = _safe_order_by_published(Comparison.objects.visible_in_language(lang))

        items: list[dict[str, Any]] = []

        g_pick = list(g_qs[:g_need])
        p_pick = list(p_qs[:p_need])
        u_pick = list(u_qs[:u_need])
        c_pick = list(c_qs[:c_need])

        items.extend([to_teaser_item(g, "guide") for g in g_pick])
        items.extend([to_teaser_item(p, "prompt") for p in p_pick])
        items.extend([to_teaser_item(u, "usecase") for u in u_pick])
        items.extend([to_teaser_item(c, "comparison") for c in c_pick])

        # Fill remaining slots with the most recent leftover items (all types together)
        deficit = max(0, limit - len(items))
        if deficit:
            taken_ids = {
                *[("guide", g.pk) for g in g_pick],
                *[("prompt", p.pk) for p in p_pick],
                *[("usecase", u.pk) for u in u_pick],
                *[("comparison", c.pk) for c in c_pick],
            }

            def rest(qs, kind):
                for obj in qs:
                    key = (kind, obj.pk)
                    if key not in taken_ids:
                        yield to_teaser_item(obj, kind)

            merged = []
            merged.extend(list(rest(g_qs[g_need: g_need + limit * 2], "guide")))
            merged.extend(list(rest(p_qs[p_need: p_need + limit * 2], "prompt")))
            merged.extend(list(rest(u_qs[u_need: u_need + limit * 2], "usecase")))
            merged.extend(list(rest(c_qs[c_need: c_need + limit * 2], "comparison")))
            merged.sort(key=lambda x: (x.get("date") or 0), reverse=True)
            items.extend(merged[:deficit])

    items.sort(key=lambda x: (x.get("date") or 0), reverse=True)
    return items[:limit]


def _rank_related(candidates: QuerySet, signals: dict[str, tuple[set, dict[int, set]]], limit: int) -> list:
    """
    The ``limit`` candidates sharing most with the source.

    ``signals`` maps a name to ``(ids of the source, ids per candidate)``, the
    most important first; each result carries its counts as ``matches``.
    Candidates without any match fill up the list, so there is always
    something to read. Ties go to the more recently published one.

    Both sides come from the published snapshots: neither editing the page
    itself nor editing a candidate may change a recommendation before the next
    publication. The snapshots are JSON, so matching happens in Python over a
    fixed number of small queries instead of in one join.
    """
    dates = dict(candidates.order_by().values_list("pk", "published_at"))

    def matches(pk) -> dict[str, int]:
        return {name: len(wanted & ids.get(pk, set())) for name, (wanted, ids) in signals.items()}

    def key(pk):
        date = dates[pk]
        return (*matches(pk).values(), date is not None, date.timestamp() if date else 0, pk)

    chosen = sorted(dates, key=key, reverse=True)[:limit]
    objects = candidates.in_bulk(chosen)
    for pk, obj in objects.items():
        obj.matches = matches(pk)
    return [objects[pk] for pk in chosen if pk in objects]


def _relation_signal(obj, candidates: QuerySet, name: str) -> tuple[set, dict[int, set]]:
    wanted = set(live_relation_ids(obj, name))
    return wanted, live_relation_sets(candidates, name) if wanted else {}


def related_guides(guide, limit=6, language_code: str | None = None):
    """Guides sharing categories, then tools; see :func:`_rank_related`."""
    if guide is None:
        return []
    candidates = Guide.objects.visible_in_language(language_code or get_language()).exclude(pk=guide.pk)
    return _rank_related(
        candidates,
        {name: _relation_signal(guide, candidates, name) for name in ("categories", "tools")},
        limit,
    )


def related_prompts(prompt, limit=6, language_code: str | None = None):
    """Prompts sharing tags, then tools; see :func:`_rank_related`."""
    candidates = Prompt.objects.visible_in_language(language_code or get_language()).exclude(pk=prompt.pk)
    return _rank_related(
        candidates,
        {name: _relation_signal(prompt, candidates, name) for name in ("tags", "tools")},
        limit,
    )


def _live_usecase_persona(usecase, language_code: str) -> str:
    """
    The published persona for `language_code`, or "" when there is no live
    signal to rank on - never the current draft translation.

    Deliberately narrower than :func:`core.projections.public_content_value`:
    that helper's state-C fallback (an entirely empty ``live_i18n``, i.e. a
    record predating the snapshot mechanism) reads the current translation
    instead, which is the right legacy contract for rendered fields. Persona
    ranking must not do that - since Beta 11.7A every currently-published use
    case has a real snapshot (backfilled by
    usecases/migrations/0006_backfill_usecase_live_state.py), so a missing
    snapshot or a missing "persona" key both mean exactly the same thing: no
    persona signal for this candidate, not "check the draft instead".
    """
    snapshot = (getattr(usecase, "live_i18n", None) or {}).get(language_code)
    if not isinstance(snapshot, dict):
        return ""
    return snapshot.get("persona") or ""


def related_usecases(usecase, limit=6, language_code: str | None = None):
    """
    Use cases for the same persona, then sharing tools; see
    :func:`_rank_related`. Personas are compared without regard to case and
    only as published in the requested language. Two missing personas are not
    a match.
    """
    lang = language_code or get_language() or "en"
    candidates = UseCase.objects.visible_in_language(lang).exclude(pk=usecase.pk)
    persona = _live_usecase_persona(usecase, lang).casefold()
    personas: dict[int, set] = {}
    if persona:
        rows = candidates.order_by().values_list(
            "pk", KeyTextTransform("persona", KeyTextTransform(lang, "live_i18n"))
        )
        personas = {pk: {(value or "").casefold()} for pk, value in rows}
    return _rank_related(
        candidates,
        {
            "persona": ({persona} if persona else set(), personas),
            "tools": _relation_signal(usecase, candidates, "tools"),
        },
        limit,
    )


def related_comparisons(comparison: Comparison, limit: int = 6, language_code: str | None = None) -> list[Comparison]:
    """
    Comparisons sharing tools, then tool categories; see :func:`_rank_related`.
    Only publicly visible tools of the published entries count.
    """
    if comparison is None:
        return []
    candidates = Comparison.objects.visible_in_language(language_code or get_language()).exclude(pk=comparison.pk)
    source = live_tool_ids_for_comparisons(Comparison.objects.filter(pk=comparison.pk)).get(comparison.pk, set())
    tools_by_pk = live_tool_ids_for_comparisons(candidates)

    categories: dict[int, set] = {}
    rows = Tool.objects.public().filter(pk__in=set(source).union(*tools_by_pk.values()))
    for tool_id, category_id in rows.values_list("pk", "categories"):
        categories.setdefault(tool_id, set())
        if category_id is not None:
            categories[tool_id].add(category_id)

    def public_tools(ids) -> set:
        return {tool_id for tool_id in ids if tool_id in categories}

    def tool_categories(ids) -> set:
        return set().union(*(categories[tool_id] for tool_id in public_tools(ids)))

    return _rank_related(
        candidates,
        {
            "tools": (public_tools(source), {pk: public_tools(ids) for pk, ids in tools_by_pk.items()}),
            "categories": (tool_categories(source), {pk: tool_categories(ids) for pk, ids in tools_by_pk.items()}),
        },
        limit,
    )


# ---------- Public inventory (Beta 8.7) ----------

PUBLIC_INVENTORY_CACHE_VERSION = "v6"  # v1 -> v2 (Beta 8.8): prompts_count is
# now language-strict (visible_in_language), so any v1 cache entry holds a
# semantically wrong (language-independent) prompt count and must never be
# served again after deployment - bumping the version key achieves that
# without a blanket cache.clear(). v2 -> v3 (Beta 8.9): comparisons_count is
# now language-strict (visible_in_language) too, for the same reason.
# v3 -> v4 (Beta 8.9a): usecases_count is now language-strict
# (visible_in_language) too, matching UseCaseListView's hardened query.
# v5 -> v6: the starter guide comes from the published snapshot.
# v4 -> v5 (Beta 8.10): guides_count is now language-strict
# (visible_in_language) too, matching GuideListView's hardened query.
PUBLIC_INVENTORY_CACHE_TIMEOUT = 300  # seconds; see docstring on get_public_inventory
PUBLIC_INVENTORY_TOP_CATEGORIES_LIMIT = 6


def _normalize_language_code(language_code: str | None) -> str:
    """
    Resolves a supported project language code: the given code if valid,
    otherwise the current Django language, otherwise LANGUAGE_CODE.
    """
    supported = {code for code, _label in settings.LANGUAGES}
    candidate = (language_code or get_language() or settings.LANGUAGE_CODE or "en")[:2]
    return candidate if candidate in supported else settings.LANGUAGE_CODE


def resolve_public_starter_guide(language_code: str) -> dict[str, str] | None:
    """
    Title and URL of the published starter guide in ``language_code``, or None.

    Everything comes from the published version: the starter stays linked while
    its next version is being written, under its published title and address,
    and changing the starter setting takes effect with the next publication.
    """
    guides = Guide.objects.visible_in_language(language_code)
    guide = (
        guides.filter(guides.public_starter_q()).order_by("-published_at", "-pk").first()
    )
    if guide is None:
        return None
    return {
        "title": public_content_value(guide, "title", language_code=language_code),
        "url": public_content_url(guide, language_code=language_code),
    }


def _visible_tool_count_filter(now) -> Q:
    """
    Per-category "how many public tools" filter.

    Mirrors ToolQuerySet.public() (published_at <= now) but has to be
    expressed as a Q across the reverse `tools` relation, so it cannot
    literally reuse that queryset method. Verified by
    catalog/tests/test_public_tool_visibility.py, which asserts both sides
    agree - a category whose only tools are scheduled for the future must
    count 0 and must not surface as a well-stocked category.
    """
    return Q(tools__published_at__lte=now)


def _compute_public_inventory(lang: str) -> dict[str, Any]:
    """
    Builds the fully-evaluated, cache-ready public inventory for one language.
    Reuses the same public visibility rules as the corresponding public list
    views instead of re-deriving status/language logic here.
    """
    with override(lang):
        now = timezone.now()

        # Beta 8.14a: unchanged semantics, now expressed via the central
        # ToolQuerySet.public() - so the count can never drift from what
        # the catalog/detail/sitemap surfaces consider public.
        tools_count = Tool.objects.public(at=now).count()

        categories_qs = (
            Category.objects.translated(lang)
            .annotate(visible_tool_count=Count("tools", filter=_visible_tool_count_filter(now), distinct=True))
            .filter(visible_tool_count__gt=0)
            .order_by("-visible_tool_count", "translations__name", "pk")
        )
        categories_count = categories_qs.count()

        catalog_list_url = reverse("catalog:list")
        top_categories = [
            {
                "name": cat.safe_translation_getter("name", language_code=lang) or "",
                "slug": cat.safe_translation_getter("slug", language_code=lang) or "",
                "tool_count": cat.visible_tool_count,
                "url": f"{catalog_list_url}?category={cat.safe_translation_getter('slug', language_code=lang)}",
            }
            for cat in categories_qs[:PUBLIC_INVENTORY_TOP_CATEGORIES_LIMIT]
        ]

        # Guides (Beta 8.10): same strict query GuideListView now uses -
        # every counted guide's detail URL is reachable in lang.
        guides_count = Guide.objects.visible_in_language(lang).count()
        # Prompts (Beta 8.8): same query PromptListView now uses - strict,
        # no cross-language fallback (unlike Guide's active_translations).
        prompts_count = Prompt.objects.visible_in_language(lang).count()
        # UseCases (Beta 8.9a): same strict query UseCaseListView now uses -
        # every counted use case's detail URL is reachable in lang.
        usecases_count = UseCase.objects.visible_in_language(lang).count()
        # Comparisons (Beta 8.9): same strict query ComparisonListView now
        # uses - every counted comparison's detail URL is reachable in lang.
        comparisons_count = Comparison.objects.visible_in_language(lang).count()

        starter_guide = resolve_public_starter_guide(lang)

    return {
        "counts": {
            "tools": tools_count,
            "categories": categories_count,
            "guides": guides_count,
            "prompts": prompts_count,
            "usecases": usecases_count,
            "comparisons": comparisons_count,
        },
        "top_categories": top_categories,
        "starter_guide": starter_guide,
    }


def _public_inventory_key(lang: str) -> str:
    return f"mentoroai:public-inventory:{PUBLIC_INVENTORY_CACHE_VERSION}:{lang}"


def forget_public_inventory() -> None:
    """Drop the cached figures once the current transaction is through, so a
    published or withdrawn page shows up (or disappears) at once."""
    keys = [_public_inventory_key(code) for code, _label in settings.LANGUAGES]
    transaction.on_commit(lambda: cache.delete_many(keys))


def get_public_inventory(language_code: str | None = None) -> dict[str, Any]:
    """
    Returns cached, language-isolated public inventory counts and highlights
    (tool/category/guide/prompt/usecase/comparison counts, up to 6 well-
    stocked categories, the public starter guide) for the homepage and
    global footer.

    Cache: language-specific key, PUBLIC_INVENTORY_CACHE_TIMEOUT (300s)
    timeout. Editorial changes become visible after at most that many
    seconds (eventual consistency) rather than through signal-based
    invalidation. The returned dict contains only primitive values - no
    QuerySets or model instances - and is safe to store in any cache
    backend.
    """
    lang = _normalize_language_code(language_code)
    cache_key = _public_inventory_key(lang)

    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    data = _compute_public_inventory(lang)
    cache.set(cache_key, data, timeout=PUBLIC_INVENTORY_CACHE_TIMEOUT)
    return data


# ---------- Helpers ----------


def _safe_order_by_published(qs):
    try:
        str(qs.order_by("-published_at").query)
        return qs.order_by("-published_at")
    except Exception:  # noqa: BLE001 - fall back to a field guaranteed to exist
        return qs.order_by("-id")


def _first(seq):
    try:
        return next(iter(seq)) if seq else ""
    except Exception:  # noqa: BLE001 - any failure to read the first item yields ""
        return ""


def _public_teaser_value(obj, field: str, language_code: str | None = None) -> str:
    """
    Beta 8.10a: returns the public, live-revision-safe value for a
    translated field ("title", "intro", "body", ...) - never the raw,
    possibly draft-in-progress translation.

    Beta 10.4: the rule itself now lives in core.projections, so the search
    adapters can reuse it (and its database-expression twin) without
    importing a private helper. This wrapper only resolves the ambient
    language for the existing teaser call sites, which may omit it; the
    public API requires the language explicitly. An unresolvable language
    keeps returning "" rather than raising, matching prior behavior.
    """
    lang = language_code or get_language()
    if not lang:
        return ""
    return public_content_value(obj, field, language_code=lang)


def _public_teaser_url(obj, kind: str, language_code: str | None = None) -> str:
    """
    Beta 8.10a: returns a live-revision-safe public URL for a teaser card.

    Guide/Prompt/UseCase's own get_absolute_url() already checks the
    live_i18n snapshot before the current translation - delegating to it
    directly (instead of reversing obj.slug, the raw current-translation
    value) closes the same draft-slug leak fixed in
    guides/views.py::_resolve_guide_by_slug().

    Beta 8.11: Comparison.get_absolute_url() now does the same (live_i18n
    first, has_translation()-guarded translation fallback, "#" instead of
    raising for a missing translation) - the former comparison-specific
    branch here (which duplicated that same logic at this one call site
    because the model method didn't do it yet) is gone; every kind now
    goes through the same, single code path.

    Beta 10.4: delegates to core.projections.public_content_url, shared with
    the search adapters.
    """
    lang = language_code or get_language()
    if not lang:
        return obj.get_absolute_url()
    return public_content_url(obj, language_code=lang)


def teaser_for_guide(g: Guide, language_code: str | None = None) -> str:
    """
    Returns the full visible-text intro/body for a Guide, for the editorial
    card to shorten.

    Beta 10.9 correction: this used to pre-cut the text itself with
    ``strip_tags(src)[:160]`` - a blind slice with no word-boundary check and
    no "..." marker, and ``strip_tags`` glues adjacent block elements
    together ("moechten.Erfahre") instead of leaving a space. Both defects
    then reached the browser untouched, because the card's own `summarize`
    filter only shortens text that is still over its length limit - text
    already cut to 160 characters never was. Returning the plain, complete
    text here and letting the card be the single place that shortens it
    (core.text.summarize_html, via the `summarize` template filter) is what
    Beta 10.9 already does for every other editorial card; this closes the
    one remaining path that duplicated the cut instead of sharing it.
    """
    src = (
        _public_teaser_value(g, "intro", language_code)
        or _public_teaser_value(g, "body", language_code)
    )
    return visible_text(src)


def teaser_for_prompt(p: Prompt, language_code: str | None = None) -> str:
    """Teaser builder for a Prompt - see teaser_for_guide for the rationale."""
    ex = ""
    examples = getattr(p, "examples", None)
    if isinstance(examples, (list, tuple)):
        ex = _first(examples)
    elif isinstance(examples, str):
        ex = examples

    body = (
        _public_teaser_value(p, "intro", language_code)
        or _public_teaser_value(p, "body", language_code)
    )

    src = ex or body
    return visible_text(src)


def teaser_for_usecase(u: UseCase, language_code: str | None = None) -> str:
    """Teaser builder for a UseCase - see teaser_for_guide for the rationale."""
    src = _public_teaser_value(u, "intro", language_code)
    return visible_text(src)


def teaser_for_comparison(c: Comparison, language_code: str | None = None) -> str:
    """Teaser builder for a Comparison - see teaser_for_guide for the rationale."""
    src = (
        _public_teaser_value(c, "intro", language_code)
        or _public_teaser_value(c, "body", language_code)
    )
    return visible_text(src)


def to_teaser_item(obj, kind: str, language_code: str | None = None) -> dict[str, Any]:
    """
    Factory that converts any supported object into the unified teaser dict
    based on kind to simplify front-end consumption.

    Beta 8.10a: title/teaser/url all go through the live-revision-safe
    _public_teaser_value()/_public_teaser_url() helpers - a guide (or
    prompt/use case/comparison) mid-revision must only ever surface its
    last published live title, intro/body and URL here, never the current
    draft translation or a draft slug.
    """
    if kind == "guide":
        return {
            "title": _public_teaser_value(obj, "title", language_code),
            "teaser": teaser_for_guide(obj, language_code=language_code),
            "url": _public_teaser_url(obj, kind, language_code),
            "date": obj.public_updated_at,
            "badge": "Guide",
        }
    if kind == "prompt":
        return {
            "title": _public_teaser_value(obj, "title", language_code),
            "teaser": teaser_for_prompt(obj, language_code=language_code),
            "url": _public_teaser_url(obj, kind, language_code),
            "date": obj.public_updated_at,
            "badge": "Prompt",
        }
    if kind == "usecase":
        return {
            "title": _public_teaser_value(obj, "title", language_code),
            "teaser": teaser_for_usecase(obj, language_code=language_code),
            "url": _public_teaser_url(obj, kind, language_code),
            "date": obj.public_updated_at,
            "badge": "Usecase",
        }
    if kind == "comparison":
        return {
            "title": _public_teaser_value(obj, "title", language_code),
            "teaser": teaser_for_comparison(obj, language_code=language_code),
            "url": _public_teaser_url(obj, kind, language_code),
            "date": obj.public_updated_at,
            "badge": "Comparison",
        }
    return {
        "title": str(obj),
        "teaser": "",
        "url": "#",
        "date": None,
        "badge": kind.title(),
    }

