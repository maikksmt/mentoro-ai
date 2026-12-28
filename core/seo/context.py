import re

from django.conf import settings
from django.utils.translation import gettext as _

from .types import SeoMeta
from .utils import absolute_url, get_og_image

#: Accounts, newsletter forms and internal tools. They stay reachable for
#: crawlers, otherwise nobody would see that they are not to be indexed.
NOT_FOR_SEARCH = re.compile(r"^/(?:(?:[a-z]{2}/)?(?:accounts?|newsletter|studio)|ops|admin|filer)(?:/|$)")


def defaults(request) -> SeoMeta:
    """For pages that do not describe themselves."""
    return SeoMeta(
        title=getattr(settings, "SITE_NAME", "Site"),
        description=_(
            "MentoroAI provides curated AI guides, a free Prompt Studio, prompt templates, tool overviews, and a clear glossary to help you work productively with modern AI technologies."),
        date="",
        author="",
        canonical=absolute_url(request.path),
        robots="noindex,follow" if NOT_FOR_SEARCH.match(request.path) else "index,follow",
        og_type="website",
        og_image=get_og_image(),
        alternates=[],
    )
