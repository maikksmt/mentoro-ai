from typing import Any

from django.db.models import QuerySet
from django.http import Http404, HttpRequest, HttpResponse
from django.urls import reverse
from django.utils.translation import get_language
from django.utils.translation import gettext as _
from django.views.generic import DetailView, ListView

from core.live_structure import public_tools
from core.seo import schema
from core.seo.utils import (
    absolute_url,
    get_og_image,
    localized_alternates,
    seo_description,
)
from core.services import related_prompts, to_teaser_item
from core.views import SeoMixin

from .live_author import resolve_prompt_live_author_display_name
from .models import Prompt
from .public import prompts_for_tool, resolve_by_slug, tools_with_prompts


class PromptListView(SeoMixin, ListView):
    model = Prompt
    template_name = "prompts/prompt_list.html"
    context_object_name = "object_list"
    paginate_by = 15

    def get_queryset(self) -> QuerySet[Prompt]:
        # Beta 11.11C4F: neither "author" nor "reviewed_by" is read by any
        # public context builder or template anymore - the author name comes
        # exclusively from the live_author snapshot column already on this
        # same row, and reviewed_by was never rendered publicly to begin
        # with. Dropping both keeps the public list free of any auth_user
        # join.
        lang = get_language()
        self.tool_slug = self.request.GET.get("tool", "")
        self.tools = tools_with_prompts(lang)
        # An unknown, hidden or unused tool is one case: no results. The answer
        # must not reveal that a tool or an assignment exists unpublished.
        self.active_tool = next((tool for tool in self.tools if tool.slug == self.tool_slug), None)
        if self.active_tool:
            return prompts_for_tool(self.active_tool, lang)
        if self.tool_slug:
            return Prompt.objects.none()
        qs = Prompt.objects.visible_in_language(lang)
        if not qs.ordered:
            qs = qs.order_by("-published_at", "-updated_at")
        return qs

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        lang = get_language()
        canonical = absolute_url(self.request.path)
        alts = localized_alternates(self.request, "prompts:list")
        title = _("AI prompts · MentoroAI")
        description = _("Browse ready-made AI prompts for writing, coding, learning, marketing and more.")
        ctx["crumbs"] = [
            ("Prompt Studio", reverse("prompt_studio:workspace")),
            (_("Templates"), self.request.path),
        ]
        ctx["seo"] = self.build_seo(
            self.request,
            title=title,
            description=description,
            og_type="website",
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
        ctx["tools"] = self.tools
        ctx["tool_slug"] = self.tool_slug
        ctx["active_tool"] = self.active_tool
        return ctx


class PromptDetailView(SeoMixin, DetailView):
    model = Prompt
    template_name = "prompts/prompt_detail.html"
    context_object_name = "object"

    def get_queryset(self) -> QuerySet[Prompt]:
        # Beta 11.11C4F: same reasoning as PromptListView.get_queryset().
        lang = get_language()
        return Prompt.objects.visible_in_language(lang)

    def get_object(self, queryset: QuerySet[Prompt] | None = None) -> Prompt:
        slug = self.kwargs.get("slug")
        if not slug:
            raise Http404("Missing slug.")
        lang = get_language()
        qs = queryset or self.get_queryset()
        obj = resolve_by_slug(qs, slug, lang)
        if not obj:
            raise Http404("Prompt not found.")
        return obj

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        lang = get_language()
        obj: Prompt = ctx["object"]
        title = obj.display_title or obj.title
        # Live values: the raw fields would show an unpublished draft here.
        desc_source = obj.display_intro or obj.display_body or title
        desc = seo_description(desc_source)
        canonical = absolute_url(self.request.path)
        og_img = getattr(obj, "hero_image_url", None)
        # Beta 11.11C4F: the public author name comes exclusively from the
        # publish-time snapshot - never from obj.author/get_full_name()/
        # username. See prompts/live_author.py for the fail-closed contract.
        author_name = resolve_prompt_live_author_display_name(obj)
        alts = localized_alternates(
            self.request,
            url_name="prompts:detail",
            obj=obj,
        )
        json_ld = {
            "@context": "https://schema.org",
            "@type": "CreativeWork",
            "@id": f"{canonical}#prompt",
            "name": title,
            "description": desc,
            "url": canonical,
            "inLanguage": lang,
            "mainEntityOfPage": canonical,
            "isPartOf": schema.website(),
            "publisher": schema.publisher(),
            **schema.person(author_name),
            **schema.dates(obj),
        }
        if og_img:
            json_ld["image"] = [og_img]

        ctx["crumbs"] = [
            (_("Prompt templates"), reverse("prompts:list")),
            (obj.display_title or _("Prompt"), self.request.path),
        ]
        ctx["seo"] = self.build_seo(
            self.request,
            title=title,
            description=desc,
            published=obj.published_at,
            date=obj.public_updated_at,
            crumbs=ctx["crumbs"],
            author=author_name,
            og_type="article",
            canonical=canonical,
            og_image=get_og_image(og_img),
            alternates=alts,
            json_ld=json_ld,
        )
        # Same resolved snapshot name backs the visible byline - passed
        # through the context rather than re-resolved in the template, so
        # there is exactly one place that interprets live_author's shape.
        ctx.setdefault("author_display_name", author_name)
        ctx.setdefault("display_title", obj.display_title)
        ctx.setdefault("display_intro", obj.display_intro)
        ctx.setdefault("display_body", obj.display_body)
        ctx.setdefault("display_outro", obj.display_outro)

        # Beta 11.11D4B: the template used to iterate `object.tools.all` - the
        # unfiltered M2M - so a prompt could render a full card linking to a
        # tool whose own detail view answers 404 (`Tool` has been gated by
        # `published_at <= now` since Beta 8.14a). The same canonical
        # `Tool.objects.public()` query every other public surface uses is
        # applied here instead, in one JOIN, keeping the M2M's own ordering.
        # Membership is the published one, see core.live_structure.
        ctx["tools"] = public_tools(obj)

        rel_qs = related_prompts(obj, limit=3, language_code=lang)
        ctx["more"] = [to_teaser_item(p, "prompt") for p in rel_qs]

        # The published slug; the preview of a draft has no private copy.
        slug = self.kwargs["slug"]
        ctx["workspace_url"] = f"{reverse('prompt_studio:workspace')}?template={slug}"

        return ctx


def prompt_list(request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
    return PromptListView.as_view()(request, *args, **kwargs)


def prompt_detail(request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
    return PromptDetailView.as_view()(request, *args, **kwargs)
