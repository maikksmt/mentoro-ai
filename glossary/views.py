from urllib.parse import urlsplit

from django.conf import settings
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils.cache import patch_vary_headers
from django.utils.functional import cached_property
from django.utils.http import url_has_allowed_host_and_scheme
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
from core.text import visible_text
from core.views import SeoMixin
from search.snippets import build_search_snippet

from .browse import Glossary, by_letter
from .explanation import explanation_html
from .models import GlossaryTerm
from .names import topic_key, topic_name
from .related import history_chapters, pages_about, related_terms


class GlossaryListView(SeoMixin, ListView):
    """
    The glossary, with search, topic and letter.

    While somebody types, htmx asks for the same address and gets the part of
    the page that changes. There is no second search with rules of its own.
    """

    template_name = "glossary/glossary_list.html"
    results_template_name = "glossary/_results.html"
    context_object_name = "terms"
    paginate_by = 50

    @cached_property
    def glossary(self) -> Glossary:
        values = self.request.GET
        return Glossary(
            get_language() or "en",
            q=values.get("q", ""), category=values.get("category", ""), letter=values.get("letter", ""),
        )

    @property
    def is_update(self) -> bool:
        headers = self.request.headers
        return headers.get("HX-Request") == "true" and headers.get("HX-History-Restore-Request") != "true"

    def get_queryset(self):
        return self.glossary.results

    def get_template_names(self):
        return [self.results_template_name if self.is_update else self.template_name]

    def render_to_response(self, context, **kwargs) -> HttpResponse:
        response = super().render_to_response(context, **kwargs)
        # One address, two answers: no cache may confuse them.
        patch_vary_headers(response, ["HX-Request"])
        if self.is_update:
            query = self.glossary.url()
            response["HX-Replace-Url"] = self.request.path + (query if query != "?" else "")
        return response

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        glossary = self.glossary
        terms = self._terms_on(ctx["page_obj"])
        ctx.update(
            glossary=glossary,
            terms=terms,
            groups=[] if glossary.is_searching else by_letter(terms),
            is_update=self.is_update,
            q=glossary.q,
            letter=glossary.letter,
            category=glossary.category,
        )
        if self.is_update:
            return ctx

        canonical = absolute_url(self.request.path)
        title = _("AI glossary · MentoroAI")
        description = _(
            "Understand key terms in AI, machine learning and data science with clear, beginner-friendly definitions."
        )
        ctx["seo"] = self.build_seo(
            self.request,
            title=title,
            description=description,
            canonical=canonical,
            alternates=localized_alternates(self.request, "glossary:list"),
            og_image=get_og_image(),
            json_ld={
                **schema.collection(title=title, description=description, url=canonical, language=glossary.language),
                "mainEntity": {
                    **self.term_set(canonical),
                    "inLanguage": glossary.language,
                    "hasDefinedTerm": [
                        {
                            "@type": "DefinedTerm",
                            "@id": f"{url}#term",
                            "name": term.term,
                            "url": url,
                        }
                        for term in terms for url in [absolute_url(term.get_absolute_url())]
                    ],
                },
            },
        )
        return ctx

    @staticmethod
    def term_set(list_url: str) -> dict[str, str]:
        """The glossary as one collection, the same on the list and on every term."""
        return {"@type": "DefinedTermSet", "@id": f"{list_url}#terms", "name": _("AI glossary"), "url": list_url}

    def _terms_on(self, page) -> list[GlossaryTerm]:
        """The terms of one page. Explanations are loaded only where a search
        found something in them that the short definition does not show."""
        pks = [entry.pk for entry in page.object_list]
        found = GlossaryTerm.objects.only("term", "slug", "short_definition", "category").in_bulk(pks)
        terms = [found[pk] for pk in pks if pk in found]
        if answer := self.glossary.answer:
            query = answer.answered_query
            named = {match.pk for match in answer.terms if match.tier}
            hidden = [
                term.pk for term in terms
                if term.pk not in named and not _shows(term.short_definition, query.words)
            ]
            texts = dict(GlossaryTerm.objects.filter(pk__in=hidden).values_list("pk", "long_definition")) if hidden else {}
            for pk, text in texts.items():
                if _shows(visible_text(text), query.words):
                    found[pk].excerpt = build_search_snippet(text, query=query, max_length=140)
        return terms


def _shows(text: str, words) -> bool:
    folded = text.casefold()
    return any(word.casefold() in folded for word in words)


class GlossaryDetailView(SeoMixin, DetailView):
    model = GlossaryTerm
    template_name = "glossary/glossary_detail.html"
    context_object_name = "term"
    slug_field = "slug"
    slug_url_kwarg = "slug"

    def get_queryset(self):
        lang = get_language() or "en"
        return GlossaryTerm.objects.filter(language=lang)

    def get_object(self, queryset=None):
        if queryset is None:
            queryset = self.get_queryset()
        return get_object_or_404(queryset, slug=self.kwargs.get(self.slug_url_kwarg))

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        term: GlossaryTerm = self.object
        siblings = list(
            GlossaryTerm.objects
            .filter(translation_group=term.translation_group)
            .exclude(pk=term.pk)
            .only("language", "slug")
        )
        definition = visible_text(term.short_definition)
        description = seo_description(term.long_definition) or f"{term.term} · {definition}"
        canonical = absolute_url(self.request.path)
        list_url = reverse("glossary:list")
        ctx["seo"] = self.build_seo(
            self.request,
            title=_("%(term)s – AI glossary · MentoroAI") % {"term": term.term},
            description=description,
            canonical=canonical,
            og_image=get_og_image(),
            alternates=self._alternates(siblings, canonical),
            json_ld={
                "@context": "https://schema.org",
                "@type": "DefinedTerm",
                "@id": f"{canonical}#term",
                "name": term.term,
                "description": definition,
                "url": canonical,
                "inLanguage": term.language,
                "mainEntityOfPage": canonical,
                "inDefinedTermSet": GlossaryListView.term_set(absolute_url(list_url)),
                "termCode": term.slug,
            },
        )
        ctx.update(
            alt_lang_terms=siblings,
            back_url=self._back_url(list_url),
            explanation=explanation_html(term.long_definition),
            topic=topic_name(term.category),
            topic_key=topic_key(term.category),
            related_terms=related_terms(term),
            pages=pages_about(term),
            chapters=history_chapters(term),
        )
        return ctx

    def _alternates(self, siblings, canonical) -> list[AltHref]:
        slugs = {row.language: row.slug for row in (*siblings, self.object)}
        alternates = []
        for code, _name in settings.LANGUAGES:
            if code in slugs:
                with override(code):
                    path = reverse("glossary:detail", kwargs={"slug": slugs[code]})
                alternates.append(AltHref(lang=code, url=absolute_url(path)))
        default = next((row.url for row in alternates if row.lang == settings.LANGUAGE_CODE), canonical)
        return [*alternates, AltHref(lang="x-default", url=default)]

    def _back_url(self, list_url: str) -> str:
        """The glossary as the reader left it: search, filters and page."""
        referrer = self.request.headers.get("Referer", "")
        if url_has_allowed_host_and_scheme(referrer, {self.request.get_host()}):
            parts = urlsplit(referrer)
            if parts.path == list_url and parts.query:
                return f"{list_url}?{parts.query}"
        return list_url
