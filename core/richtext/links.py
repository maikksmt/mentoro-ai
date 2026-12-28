"""
Links to other websites open in a new tab.

``render_content`` stays the only place that sanitizes; this module works on
its result and sets ``target`` and ``rel`` of links that leave MentoroAI, at
the moment a page is rendered. Stored content is never changed, and an author
does not have to think of it. Links within MentoroAI stay as they were written.
"""
from __future__ import annotations

import re
from html import unescape
from urllib.parse import urlsplit

from django.conf import settings
from django.utils.safestring import SafeString, mark_safe

from core.richtext.render import render_content

#: Any start tag as the sanitizer writes it: every value in double quotes,
#: with quotes inside escaped. Reading all tags, not only links, keeps text
#: inside another tag's attribute from being taken for a link.
_START_TAG = re.compile(r'<([a-z][a-z0-9]*)((?:\s+[^\s"=<>/]+(?:="[^"]*")?)*)\s*/?>')
_ATTRIBUTE = re.compile(r'([^\s"=<>/]+)(?:="([^"]*)")?')


def is_external(url: str) -> bool:
    """Whether ``url`` is a web address outside MentoroAI."""
    try:
        parts = urlsplit(url.strip())
        host = (parts.hostname or "").rstrip(".")
    except ValueError:  # e.g. "http://[" - not an address a browser could open
        return False
    if parts.scheme not in ("", "http", "https") or not host:
        return False
    own = (urlsplit(settings.SITE_URL).hostname or "").removeprefix("www.")
    return host != own and not host.endswith(f".{own}")


def _in_new_tab(match: re.Match[str]) -> str:
    if match[1] != "a":
        return match[0]
    attributes = dict(_ATTRIBUTE.findall(match[2]))
    if not is_external(unescape(attributes.get("href", ""))):
        return match[0]
    rel = attributes.get("rel", "").split()
    if "noopener" not in rel:
        rel.append("noopener")
    attributes |= {"target": "_blank", "rel": " ".join(rel)}
    return "<a" + "".join(f' {name}="{value}"' for name, value in attributes.items()) + ">"


def render_page_content(value) -> SafeString:
    """Sanitized rich text as a page shows it."""
    # Only fixed values are added; all others are taken over as they were escaped.
    return mark_safe(_START_TAG.sub(_in_new_tab, render_content(value)))  # nosec B308 B703
