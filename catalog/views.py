from urllib.parse import urlencode

from django.conf import settings
from django.db.models import Q
from django.http import Http404
from django.urls import reverse
from django.utils.translation import get_language, override
from django.utils.translation import gettext as _
from django.views.generic import DetailView, ListView

from core.seo import schema
from core.seo.types import AltHref
from core.seo.utils import (
    absolute_url,
    get_og_image,
    localized_alternates,
    seo_description,
)
from core.services import pages_with_tool, to_teaser_item
from core.text import visible_text
from core.views import SeoMixin
from prompts.public import prompts_for_tool

from .models import Category, Tool


def category_alternates(category: Category) -> list[AltHref]:
    """The page of a category in every language that has a name for it."""
    alternates = []
    for row in category.translations.all():
        with override(row.language_code):
            url = f"{absolute_url(reverse('catalog:list'))}?{urlencode({'category': row.slug})}"
        alternates.append(AltHref(lang=row.language_code, url=url))
    default = next((a.url for a in alternates if a.lang == settings.LANGUAGE_CODE), alternates[0].url)
    return [*alternates, AltHref(lang="x-default", url=default)]


class ToolListView(SeoMixin, ListView):
    model = Tool
    template_name = "catalog/tool_list.html"
    context_object_name = "object_list"
    paginate_by = 15

    def get_queryset(self):
        lang = get_language()
        q = self.request.GET.get("q") or ""
        free = self.request.GET.get("free") or ""
        category_slug = self.request.GET.get("category") or ""

        # Beta 8.14a: same rule as before, now via the central
        # ToolQuerySet.public() instead of an inline copy of the time filter.
        qs = (
            Tool.objects.public().language(lang)
            .prefetch_related("categories", "translations", "categories__translations")
        )

        if q:
            qs = qs.filter(
                Q(translations__name__icontains=q)
                | Q(translations__short_description__icontains=q)
                | Q(translations__long_description__icontains=q)
            )

        if free == "1" and hasattr(Tool, "free_tier"):
            qs = qs.filter(free_tier=True)

        if category_slug:
            qs = qs.filter(categories__translations__slug=category_slug)

        qs = qs.distinct()

        if hasattr(Tool, "updated_at"):
            qs = qs.order_by("-updated_at")
        elif hasattr(Tool, "created_at"):
            qs = qs.order_by("-created_at")
        else:
            qs = qs.order_by("pk")

        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        q = self.request.GET.get("q") or ""
        free = self.request.GET.get("free") == "1"
        category_slug = self.request.GET.get("category") or ""
        lang = get_language()
        title = _("AI tools catalog")
        description = _(
            "Discover AI tools for productivity, marketing, coding, creatives and more to find the best match for your needs."
        )

        categories = (
            Category.objects
            .translated(lang)
            .order_by("translations__name")
        )
        active_cat = categories.filter(Q(translations__slug=category_slug)).first()

        canonical = absolute_url(self.request.path)
        alts = localized_alternates(self.request, "catalog:list")
        crumbs = [(_("Tools"), self.request.path)]
        indexable_query = {}
        if active_cat and ctx["paginator"].count >= Category.MIN_TOOLS_FOR_SEARCH:
            indexable_query = {"category": active_cat.slug}
            title = _("AI tools for %(category)s · MentoroAI") % {"category": active_cat.name}
            description = visible_text(active_cat.description) or _(
                "AI tools in the category %(category)s: what they can do, what they cost and which languages they support."
            ) % {"category": active_cat.name}
            alts = category_alternates(active_cat)
        ctx["seo"] = self.build_seo(
            self.request,
            title=title,
            description=description,
            canonical=canonical,
            alternates=alts,
            og_image=get_og_image(),
            crumbs=crumbs,
            indexable_query=indexable_query,
            json_ld=schema.collection(
                title=title, description=description, url=canonical, language=lang,
                items=[(tool.name, tool.get_absolute_url(lang)) for tool in ctx["object_list"]],
                start=ctx["page_obj"].start_index(),
            ),
        )

        ctx.update(
            {
                "q": q,
                "free": free,
                "category": category_slug,
                "active_cat": active_cat,
                "categories": categories,
                "crumbs": crumbs,
            }
        )
        return ctx


class ToolDetailView(SeoMixin, DetailView):
    model = Tool
    template_name = "catalog/tool_detail.html"
    context_object_name = "object"
    slug_field = "slug"
    slug_url_kwarg = "slug"
    MAX_PROMPTS = 6

    def _related_tools(self, obj: Tool):
        lang = get_language()
        qs = Tool.objects.public().language(lang).exclude(pk=obj.pk)
        qs = qs.filter(categories__in=obj.categories.all())
        return qs.distinct()[:3]

    def _prompts(self, obj: Tool) -> dict:
        """The newest published prompts for this tool, and whether there are more."""
        found = list(prompts_for_tool(obj, get_language())[: self.MAX_PROMPTS + 1])
        return {
            "tool_prompts": [to_teaser_item(prompt, "prompt") for prompt in found[: self.MAX_PROMPTS]],
            "has_more_prompts": len(found) > self.MAX_PROMPTS,
        }

    def get_object(self, queryset=None):
        slug = self.kwargs["slug"]
        lang = get_language()
        # Beta 8.14a: .public() - this resolver previously had NO temporal
        # filter at all (unlike ToolListView/_related_tools/the inventory
        # count), so a tool scheduled for a future published_at was already
        # reachable under its public detail URL and returned HTTP 200.
        # Confirmed by reproduction before the fix. The language handling
        # below is untouched: slug is a shared field and the cross-language
        # fallback stays intentional (see test_language_fallback.py).
        obj = (
            Tool.objects
            .public()
            .language(lang)
            .filter(slug=slug)
            .distinct()
            .first()
        )

        if obj is None:
            raise Http404(_("Tool does not exist"))

        return obj

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        obj: Tool = ctx["object"]
        lang = get_language()

        title_ = obj.safe_translation_getter("name", any_language=True) or str(obj)
        title = _("%(tool)s – AI tool · MentoroAI") % {"tool": title_}
        desc = seo_description(obj.short_description, obj.long_description) or title_
        canonical = absolute_url(self.request.path)
        og_img = getattr(obj, "hero_image_url", None)
        alts = localized_alternates(self.request, obj=obj)
        # The page is ours, the tool is its vendor's. The stored rating is no
        # review with a method behind it and therefore stays out.
        tool = {
            "@type": "SoftwareApplication",
            "@id": f"{canonical}#tool",
            "name": title_,
            "description": visible_text(obj.short_description) or desc,
        }
        if obj.website:
            tool["url"] = obj.website
        if obj.logo:
            tool["image"] = absolute_url(obj.logo.url)
        if categories := [category.name for category in obj.categories.all()]:
            tool["applicationCategory"] = categories
        if obj.vendor:
            tool["provider"] = {"@type": "Organization", "name": obj.vendor}
        json_ld = {
            "@context": schema.CONTEXT,
            "@type": "WebPage",
            "@id": f"{canonical}#webpage",
            "name": title,
            "description": desc,
            "url": canonical,
            "inLanguage": lang,
            "isPartOf": schema.website(),
            "publisher": schema.publisher(),
            "mainEntity": tool,
        }
        crumbs = [
            (_("Tools"), reverse("catalog:list")),
            (title_, self.request.path),
        ]

        ctx["seo"] = self.build_seo(
            self.request,
            title=title,
            description=desc,
            canonical=canonical,
            crumbs=crumbs,
            # Without a translation the page shows the text of another language.
            robots=None if obj.has_translation(lang) else "noindex,follow",
            og_image=get_og_image(og_img),
            alternates=alts,
            json_ld=json_ld,
        )

        ctx.update(
            {
                "related_tools": self._related_tools(obj),
                **self._prompts(obj),
                "tool_pages": [{**to_teaser_item(page, kind), "kind": kind} for page, kind in pages_with_tool(obj)],
                "crumbs": crumbs,
            }
        )
        return ctx
