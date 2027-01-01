# content/views/ai_history.py
# GPL-3.0-or-later, with additional terms under its section 7 (c) and (e): docs/BRAND_ASSETS_LICENSE.md
import datetime

from django.templatetags.static import static
from django.utils.translation import gettext as _
from django.views.generic import TemplateView

from content.ai_history.chapters import CHAPTERS, RESEARCH_DATE
from content.ai_history.images import IMAGES
from content.ai_history.sources import SOURCES
from content.ai_history.text import current_language
from content.ai_history.timeline import LINES, MILESTONES
from core.seo import schema
from core.seo.utils import absolute_url, get_og_image, localized_alternates
from core.views import SeoMixin
from glossary.models import GlossaryTerm
from guides.models import Guide


def _related_entries(language: str) -> dict[str, dict[str, list]]:
    """
    Glossary terms and guides per chapter. An entry that does not exist or is
    not public in this language is left out, so no link leads nowhere.
    """
    column = 0 if language == "de" else 1

    def slugs(attribute):
        return {pair[column] for chapter in CHAPTERS for pair in getattr(chapter, attribute)}

    terms = {
        term.slug: {"title": term.term, "url": term.get_absolute_url()}
        for term in GlossaryTerm.objects.filter(language=language, slug__in=slugs("glossary"))
    }
    guides = {}
    for guide in Guide.objects.visible_in_language(language).filter(
        translations__language_code=language, translations__slug__in=slugs("guides")
    ).distinct():
        url = guide.get_absolute_url(language=language)
        guides[url.rstrip("/").rsplit("/", 1)[-1]] = {"title": guide.display_title, "url": url}

    return {
        chapter.id: {
            "glossary": [terms[pair[column]] for pair in chapter.glossary if pair[column] in terms],
            "guides": [guides[pair[column]] for pair in chapter.guides if pair[column] in guides],
        }
        for chapter in CHAPTERS
    }


class AiHistoryView(SeoMixin, TemplateView):
    """
    The topic page "The History of Artificial Intelligence". Its content lives
    in content/ai_history/ and templates/content/ai_history/, not in the
    database (docs/AI_HISTORY.md).
    """

    template_name = "content/ai_history/page.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        language = current_language()
        canonical = absolute_url(self.request.path)
        title = _("The History of Artificial Intelligence – From Its Foundations to 2026")
        description = _(
            "How AI came about: eight chapters from Turing and the perceptron to ChatGPT and AI agents, with a timeline, historical pictures, diagrams and sources."
        )
        og_image = get_og_image(static(f"img/ai-history/og-{language}.jpg"))
        research_date = datetime.date.fromisoformat(RESEARCH_DATE)

        crumbs = [(_("History of AI"), self.request.path)]
        ctx["seo"] = self.build_seo(
            self.request,
            title=title,
            description=description,
            og_type="article",
            canonical=canonical,
            alternates=localized_alternates(self.request, "content:ai-history"),
            og_image=og_image,
            crumbs=crumbs,
            json_ld={
                "@context": "https://schema.org",
                "@type": "WebPage",
                "@id": canonical + "#webpage",
                "url": canonical,
                "name": title,
                "description": description,
                "inLanguage": language,
                "primaryImageOfPage": {"@type": "ImageObject", "url": og_image},
                "isPartOf": schema.website(),
                "publisher": schema.publisher(),
                "about": {"@type": "Thing", "name": _("History of artificial intelligence")},
                "temporalCoverage": f"1931/{research_date.year}",
                "hasPart": [
                    {
                        "@type": "WebPageElement",
                        "name": str(chapter.title),
                        "url": f"{canonical}#{chapter.id}",
                    }
                    for chapter in CHAPTERS
                ],
            },
        )

        related = _related_entries(language)
        ctx.update(
            title=title,
            crumbs=crumbs,
            text_directory=f"content/ai_history/text/{language}",
            research_date=research_date,
            chapters=[
                {
                    "chapter": chapter,
                    "next": CHAPTERS[index + 1] if index + 1 < len(CHAPTERS) else None,
                    **related[chapter.id],
                    "sources": [source for source in SOURCES if source.chapter == chapter.id],
                }
                for index, chapter in enumerate(CHAPTERS)
            ],
            outline=[
                ("introduction", _("What this is about")),
                ("timeline", _("Timeline")),
                *((chapter.id, f"{chapter.number}. {chapter.title}") for chapter in CHAPTERS),
                ("conclusion", _("What remains, what is open")),
                ("sources", _("Sources")),
                ("image-credits", _("Image credits")),
            ],
            milestones=MILESTONES,
            lines=LINES,
            images=IMAGES,
        )
        return ctx
