from django.conf import settings
from django.utils.translation import get_language
from django.utils.translation import gettext as _
from django.views.generic import TemplateView

from core.seo import schema
from core.seo.utils import absolute_url, get_og_image, localized_alternates
from core.views import SeoMixin


class AboutView(SeoMixin, TemplateView):
    """How texts and tool entries are made. Every sentence is a public promise
    of the owner; change one only with their word (docs/SEO_GEO.md)."""

    template_name = "content/about.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["contact_email"] = settings.SITE_CONTACT_EMAIL
        canonical = absolute_url(self.request.path)
        title = _("About MentoroAI: how our content is made")
        description = _(
            "How texts on MentoroAI are written and checked, what AI does in the process, how tools are selected and who pays for entries: nobody."
        )
        ctx["seo"] = self.build_seo(
            self.request,
            title=title,
            description=description,
            canonical=canonical,
            alternates=localized_alternates(self.request, "about"),
            og_image=get_og_image(),
            json_ld=schema.about(title=title, description=description, url=canonical, language=get_language()),
        )
        return ctx
