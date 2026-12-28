# usecases/views.py
from typing import Any

from django.db.models import Q, QuerySet
from django.http import Http404
from django.urls import reverse
from django.utils.translation import get_language
from django.utils.translation import gettext as _
from django.views.generic import DetailView, ListView

from catalog.filtering import CategoryFilterMixin
from catalog.models import Category
from core.live_structure import live_relation_ids, public_tools
from core.models.editorial import EditorialWorkflowMixin, public_date_expression
from core.seo import schema
from core.seo.utils import (
    absolute_url,
    get_og_image,
    localized_alternates,
    seo_description,
)
from core.services import page_suggestions
from core.views import SeoMixin

from .models import UseCase


def _resolve_by_slug(qs: QuerySet[UseCase], slug: str, language_code: str) -> UseCase | None:
    """
    Beta 8.11: mirrors guides/views.py::_resolve_guide_by_slug() and the
    identical fix in prompts/views.py - once a use case has a live_i18n
    snapshot for language_code, that snapshot's slug is the SOLE public
    slug for that language; the current translation slug is not tried at
    all. A status=PUBLISHED record whose translation slug has diverged from
    its own live_i18n snapshot (e.g. via a direct DB write bypassing the
    admin's auto-review guard) therefore resolves only the live slug, never
    the diverged one - confirmed via reproduction in
    usecases/tests/test_draft_slug_leak.py.

    Beta 11.7 makes that live-slug-first order load-bearing rather than
    merely defensive: visible_in_language() now admits review/approved use
    cases that still have a live revision, so `qs` routinely contains
    objects whose current translation slug is a *saved draft* slug. The
    live_i18n branch below is what keeps that draft slug unresolvable until
    the object is published again.

    The narrow backward-compatibility fallback to the current translation's
    public_slug/slug applies ONLY to use cases that are strictly `published`
    AND have no live_i18n entry for this language at all (a historical
    record predating the live-snapshot mechanism). Keeping that branch
    pinned to STATUS_PUBLISHED is deliberate: a review-status object without
    a snapshot in this language must not fall through to its draft slug.

    Language matching is scoped throughout (translations__language_code=
    language_code), so a bilingual use case's slug in the other language
    can never resolve under this prefix either.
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


class UseCaseListView(CategoryFilterMixin, SeoMixin, ListView):
    paginate_by = 15
    template_name = "usecases/list.html"
    context_object_name = "object_list"

    def get_queryset(self) -> QuerySet[UseCase]:
        lang = get_language()
        # Beta 8.9a: visible_in_language() (strict, no cross-language
        # fallback) instead of .published.active_translations() - every
        # card's detail URL must actually resolve under the active language
        # (see UseCaseDetailView's strict slug match, hardened alongside this).
        return (
            self.in_category(UseCase.objects.visible_in_language(lang), lang)
            .select_related("author", "reviewed_by")
            .order_by("-published_at", public_date_expression().desc())
        )

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        lang = get_language()
        canonical = absolute_url(self.request.path)
        alts = localized_alternates(self.request, "usecases:list")
        ctx.update(self.topic_context())
        ctx["crumbs"] = [(_("Practical Examples"), self.request.path)]
        title = _("Practical AI examples · MentoroAI")
        description = _(
            "Practical examples of AI at work: specific tasks with input, result, checks and limits, for everyday life, learning and work."
        )
        ctx["seo"] = self.build_seo(
            self.request,
            title=title,
            description=description,
            canonical=canonical,
            alternates=alts,
            og_image=get_og_image(),
            crumbs=ctx["crumbs"],
            json_ld=schema.collection(
                title=title, description=description, url=canonical, language=lang,
                items=[(row.display_title, row.get_absolute_url(language=lang)) for row in ctx["object_list"]],
                start=ctx["page_obj"].start_index(),
            ),
        )
        return ctx


class UseCaseDetailView(SeoMixin, DetailView):
    model = UseCase
    template_name = "usecases/detail.html"
    context_object_name = "object"

    def get_queryset(self) -> QuerySet[UseCase]:
        # Beta 8.9a: visible_in_language() (strict, no cross-language
        # fallback, published-only) instead of the completely unguarded
        # UseCase.objects.all() - the old query had neither a status filter
        # (drafts were publicly resolvable by slug) nor a language filter
        # (an EN-only use case rendered its English content under a /de/
        # URL, confirmed empirically rather than 404ing).
        lang = get_language()
        return UseCase.objects.visible_in_language(lang).select_related("author", "reviewed_by").prefetch_related("tools")

    def get_object(self, queryset: QuerySet[UseCase] | None = None) -> UseCase:
        slug = self.kwargs.get("slug")
        if not slug:
            raise Http404("Missing slug.")
        lang = get_language()
        qs = queryset or self.get_queryset()
        obj = _resolve_by_slug(qs, slug, lang)
        if not obj:
            raise Http404("UseCase not found.")
        return obj

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        obj: UseCase = ctx["object"]
        lang = get_language()
        title = getattr(obj, "display_title", None) or getattr(obj, "title", None) or str(obj)
        desc_source = getattr(obj, "display_intro", None) or getattr(obj, "display_body", None) or title
        desc = seo_description(desc_source)
        canonical = absolute_url(obj.get_absolute_url())
        og_img = getattr(obj, "hero_image_url", None)
        author_obj = getattr(obj, "author", None)
        author_name = ""
        if author_obj:
            author_name = (author_obj.get_full_name() or getattr(author_obj, "username", "") or "")

        alts = localized_alternates(
            self.request,
            url_name="usecases:detail",
            obj=obj,
        )
        # schema.org has no type for case studies.
        json_ld = schema.article(
            obj, title=title, description=desc, url=canonical, language=lang, author=author_name,
        )
        # Beta 11.11D4B: previously `obj.tools.all()` - the unfiltered M2M -
        # which fed both this JSON-LD `mentions` block and the template's tool
        # cards, so a tool whose detail view answers 404 (`published_at > now`,
        # gated since Beta 8.14a) was advertised in structured data with an
        # absolute URL and linked on the page. Resolved through the same
        # canonical `Tool.objects.public()` query every other public surface
        # uses, in one JOIN, keeping the M2M's own ordering. Membership is
        # the published one, see core.live_structure.
        tools = public_tools(obj)
        if tools:
            json_ld["mentions"] = [
                {
                    "@type": "SoftwareApplication",
                    "name": t.name,
                    "url": absolute_url(t.get_absolute_url()),
                }
                for t in tools
            ]
        if og_img:
            json_ld["image"] = [og_img]

        ctx["crumbs"] = [
            (_("Practical Examples"), reverse("usecases:list")),
            (obj.display_title or _("Practical Example"), self.request.path),
        ]
        ctx["seo"] = self.build_seo(
            self.request,
            title=title,
            description=desc,
            published=obj.published_at,
            date=obj.public_updated_at,
            crumbs=ctx["crumbs"],
            author=author_name or None,
            og_type="article",
            canonical=canonical,
            og_image=get_og_image(og_img),
            alternates=alts,
            json_ld=json_ld,
        )
        ctx.setdefault("display_title", obj.display_title)
        ctx.setdefault("display_intro", obj.display_intro)
        ctx.setdefault("display_body", obj.display_body)
        ctx.setdefault("display_outro", obj.display_outro)
        ctx.setdefault("display_persona", obj.display_persona)
        # Beta 11.11D4B: the already-filtered list from above, so the template
        # renders exactly what the structured data advertises and never runs a
        # query of its own.
        ctx["tools"] = tools
        ctx["categories"] = Category.objects.with_public_tools(lang).filter(pk__in=live_relation_ids(obj, "categories"))
        ctx.update(page_suggestions(obj, lang))
        ctx["lastmod"] = getattr(obj, "public_updated_at", None) or getattr(obj, "published_at", None) or getattr(obj,
                                                                                                           "created_at",
                                                                                                           None)
        return ctx
