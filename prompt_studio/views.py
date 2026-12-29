from __future__ import annotations

import secrets
from typing import Any
from urllib.parse import urlencode

from django.core.validators import slug_re
from django.http import HttpRequest, HttpResponse
from django.middleware.csrf import get_token
from django.urls import reverse
from django.utils.translation import get_language
from django.utils.translation import gettext as _
from django.views.generic import TemplateView

from catalog.models import Tool
from core.seo import schema
from core.seo.utils import absolute_url, get_og_image, localized_alternates
from core.views import SeoMixin
from prompts.models import Prompt
from prompts.public import recommended_tools, resolve_by_slug

from .account import storage_of
from .encryption import is_available
from .plain_text import prompt_text

#: What this page may load and where it may send something. Scripts are our own
#: files and the inline ones of this response.
#: ``connect-src`` keeps them from sending what a visitor writes. Only for users
#: who switched on the storage in their account does it name one address, the one
#: that takes their projects (account.py). The policy
#: covers this page only; what lies in the browser's storage can be read by every
#: page of the site and is therefore encrypted (static/js/prompt-studio/storage.js).
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; "
    "script-src 'self' 'nonce-{nonce}'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; "
    "font-src 'self'; "
    "connect-src {connect}; "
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
    Storing in the account has addresses of its own (account.py).
    """

    template_name = "prompt_studio/workspace.html"
    http_method_names = ("get", "head", "options")

    def get(self, request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        nonce = secrets.token_urlsafe(16)
        stores_in_account = storage_of(request.user) is not None
        response = super().get(request, *args, csp_nonce=nonce, stores_in_account=stores_in_account, **kwargs)
        connect = request.build_absolute_uri(reverse("prompt_studio:account")) if stores_in_account else "'none'"
        response["Content-Security-Policy"] = CONTENT_SECURITY_POLICY.format(nonce=nonce, connect=connect)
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
        tools = recommended_tools(prompt)
        return {
            "title": prompt.display_title,
            "text": prompt_text(prompt.display_body),
            "url": prompt.get_absolute_url(),
            # One recommended tool is a sensible default, several are a choice.
            "tool": tools[0].name if len(tools) == 1 else "",
        }

    def _account(self, stores_in_account: bool) -> dict[str, Any] | None:
        """What the editor has to know about storing in the account."""
        if stores_in_account:
            return {"url": reverse("prompt_studio:account"), "token": get_token(self.request)}
        if not is_available():
            return None
        if self.request.user.is_authenticated:
            return {"settings": reverse("account_dashboard") + "#prompt-storage"}
        return {"login": f"{reverse('account_login')}?{urlencode({'next': self.request.path})}"}

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        language = get_language()
        template_slug = self.request.GET.get("template", "")
        tool_slug = self.request.GET.get("tool", "")
        tools = [
            {"slug": tool.slug, "name": tool.name}
            for tool in Tool.objects.public().for_prompts().language(language).prefetch_related("translations")
        ]
        tools.sort(key=lambda tool: tool["name"].casefold())
        without_prompts = (
            bool(slug_re.match(tool_slug))
            and Tool.objects.public().filter(slug=tool_slug, prompt_input="no").exists()
        )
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
            "toolWithoutPrompts": without_prompts,
            "library": reverse("prompts:list"),
            "account": self._account(kwargs["stores_in_account"]),
        }
        return ctx
