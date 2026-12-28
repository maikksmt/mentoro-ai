from urllib.parse import urlencode

from django.conf import settings
from django.db.models import Case, Q, When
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
from core.services import pages_in_category, pages_with_tool, to_teaser_item
from core.text import visible_text
from core.views import SeoMixin
from prompts.public import prompts_for_tool
from search.adapters.tools import ToolSearchAdapter
from search.query import normalize_search_query
from search.services import search_site

from .models import Category, Tool
from .related import similar_tools


def category_alternates(category: Category) -> list[AltHref]:
    """The page of a category in every language that has a name for it."""
    alternates = []
    for row in category.translations.all():
        with override(row.language_code):
            url = f"{absolute_url(reverse('catalog:list'))}?{urlencode({'category': row.slug})}"
        alternates.append(AltHref(lang=row.language_code, url=url))
    default = next((a.url for a in alternates if a.lang == settings.LANGUAGE_CODE), alternates[0].url)
    return [*alternates, AltHref(lang="x-default", url=default)]


#: Said in a catalogue of AI tools, these words tell nothing apart.
GENERIC_WORDS = {"ai", "ki", "tool", "tools"}


def tools_matching(raw_query: str, language_code: str) -> list[int]:
    """
    Public tools for a query, the best first: what the search of the website
    finds. The catalogue also lists tools without a translation, so names and
    providers count in every language.
    """
    query = normalize_search_query(raw_query)
    name = query.value
    telling = [word for word in query.words if word.lower() not in GENERIC_WORDS]
    response = search_site(
        raw_query=" ".join(telling) if telling and not query.has_operators else name, language_code=language_code,
        adapters=(ToolSearchAdapter(),), glossary=lambda **_query: (),
    )
    found = [result.object_id for result in response.results]
    if name:
        named = Tool.objects.public().filter(Q(translations__name__icontains=name) | Q(vendor__icontains=name))
        found += named.exclude(pk__in=found).order_by("pk").distinct().values_list("pk", flat=True)
    return found


class ToolListView(SeoMixin, ListView):
    model = Tool
    template_name = "catalog/tool_list.html"
    context_object_name = "object_list"
    paginate_by = 15

    def get_queryset(self):
        lang = get_language()
        q = self.request.GET.get("q") or ""
        category_slug = self.request.GET.get("category") or ""

        qs = (
            Tool.objects.public().language(lang)
            .prefetch_related("categories", "translations", "categories__translations")
            .order_by("-updated_at", "-pk")
        )
        if self.request.GET.get("free") == "1":
            qs = qs.free_to_use()
        if category_slug:
            qs = qs.filter(categories__translations__slug=category_slug).distinct()
        if q:
            found = tools_matching(q, lang)
            best_first = Case(*[When(pk=pk, then=place) for place, pk in enumerate(found)], default=len(found))
            qs = qs.filter(pk__in=found).annotate(place=best_first).order_by("place")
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

        categories = Category.objects.with_public_tools(lang).prefetch_related("translations")
        active_cat = categories.filter(translations__slug=category_slug).first() if category_slug else None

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
                "category_pages": pages_in_category(active_cat) if active_cat and not q else [],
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
        # filter at all (unlike ToolListView/the inventory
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
                "related_tools": similar_tools(obj, lang),
                **self._prompts(obj),
                "tool_pages": pages_with_tool(obj),
                "crumbs": crumbs,
            }
        )
        return ctx
