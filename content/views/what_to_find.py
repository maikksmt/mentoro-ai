from django.utils.translation import get_language
from django.utils.translation import gettext as _
from django.views.generic import TemplateView

from core.seo import schema
from core.seo.utils import absolute_url, get_og_image, localized_alternates
from core.views import SeoMixin


class WhatToFindView(SeoMixin, TemplateView):
    """What the content areas of the website are for."""

    template_name = "content/what-to-find.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        canonical = absolute_url(self.request.path)
        title = _("What can I find on MentoroAI?")
        description = _(
            "Glossary, guides, Prompt Studio, practical examples and tools: what each area of MentoroAI is for and which one answers your question."
        )
        ctx["seo"] = self.build_seo(
            self.request,
            title=title,
            description=description,
            canonical=canonical,
            alternates=localized_alternates(self.request, "what-to-find"),
            og_image=get_og_image(),
            json_ld=schema.collection(
                title=title, description=description, url=canonical, language=get_language(),
            ),
        )
        return ctx
