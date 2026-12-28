from __future__ import annotations

import secrets
from typing import Any

from django.core.validators import slug_re
from django.http import HttpRequest, HttpResponse
from django.urls import reverse
from django.utils.translation import get_language
from django.utils.translation import gettext as _
from django.views.generic import TemplateView

from catalog.models import Tool
from core.live_structure import public_tools
from core.seo import schema
from core.seo.utils import absolute_url, get_og_image, localized_alternates
from core.views import SeoMixin
from prompts.models import Prompt
from prompts.public import resolve_by_slug

from .plain_text import prompt_text

#: What this page may load and where it may send something. Scripts are our own
#: files, two pinned ones from elsewhere and the inline ones of this response.
#: ``connect-src`` keeps them from sending what a visitor writes. The policy
#: covers this page only; what lies in the browser's storage can be read by every
#: page of the site and is therefore encrypted (static/js/prompt-studio/storage.js).
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; "
    "script-src 'self' 'nonce-{nonce}' https://cdn.jsdelivr.net/npm/htmx.org@2.0.8/dist/htmx.min.js "
    "https://cdn.kiprotect.com/klaro/v0.7.22/klaro.js; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; "
    "font-src 'self'; "
    "connect-src 'none'; "
    "frame-src 'none'; "
    "worker-src 'none'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "form-action 'self'; "
    "frame-ancestors 'none'"
)


class PromptStudioView(SeoMixin, TemplateView):
    """
    The page in which visitors write and improve their own prompts.

    It accepts no input beyond two names of public things: ``?template=`` a
    published prompt and ``?tool=`` a public tool. Both only fill the editor.
    """

    template_name = "prompt_studio/workspace.html"
    http_method_names = ("get", "head", "options")

    def get(self, request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        nonce = secrets.token_urlsafe(16)
        response = super().get(request, *args, csp_nonce=nonce, **kwargs)
        response["Content-Security-Policy"] = CONTENT_SECURITY_POLICY.format(nonce=nonce)
        # Differs from the value of all other pages. A page that opened this one
        # therefore loses its hold on it and cannot read the open prompt.
        response["Cross-Origin-Opener-Policy"] = "same-origin-allow-popups"
        response["Referrer-Policy"] = "same-origin"
        return response

    def _template(self, slug: str, language: str) -> dict[str, Any] | None:
        """The published text of a prompt in ``language``, nothing else of it."""
        if not slug_re.match(slug):
            return None
        prompt = resolve_by_slug(Prompt.objects.visible_in_language(language), slug, language)
        if prompt is None:
            return None
        tools = public_tools(prompt)
        return {
            "title": prompt.display_title,
            "text": prompt_text(prompt.display_body),
            "url": prompt.get_absolute_url(),
            # One recommended tool is a sensible default, several are a choice.
            "tool": tools[0].name if len(tools) == 1 else "",
        }

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        language = get_language()
        template_slug = self.request.GET.get("template", "")
        tool_slug = self.request.GET.get("tool", "")
        tools = [
            {"slug": tool.slug, "name": tool.name}
            for tool in Tool.objects.public().language(language).prefetch_related("translations")
        ]
        tools.sort(key=lambda tool: tool["name"].casefold())
        template = self._template(template_slug, language) if template_slug else None

        title = _("Prompt Studio: create and improve prompts · MentoroAI")
        description = _(
            "Write, check and improve your own AI prompts for free. No account, and your text stays in your browser."
        )
        canonical = absolute_url(self.request.path)
        ctx["crumbs"] = [("Prompt Studio", self.request.path)]
        ctx["seo"] = self.build_seo(
            self.request,
            title=title,
            description=description,
            og_type="website",
            canonical=canonical,
            alternates=localized_alternates(self.request, "prompt_studio:workspace"),
            og_image=get_og_image(),
            crumbs=ctx["crumbs"],
            json_ld={
                "@context": "https://schema.org",
                "@type": "WebApplication",
                "name": "Prompt Studio",
                "description": description,
                "url": canonical,
                "inLanguage": language,
                "applicationCategory": "UtilitiesApplication",
                "operatingSystem": "Web",
                "isAccessibleForFree": True,
                "isPartOf": schema.website(),
                "publisher": schema.publisher(),
            },
        )
        ctx["no_tracking"] = True
        ctx["tools"] = tools
        ctx["studio_data"] = {
            "language": language,
            "template": template,
            "templateMissing": bool(template_slug) and template is None,
            "tool": next((tool["name"] for tool in tools if tool["slug"] == tool_slug), ""),
            "toolMissing": bool(tool_slug) and all(tool["slug"] != tool_slug for tool in tools),
            "library": reverse("prompts:list"),
        }
        return ctx
