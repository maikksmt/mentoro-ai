"""
Outline of a long text, built while a page renders.

``render_content`` stays the only place that sanitizes; this module works on
its result and only adds ``id`` attributes to second-level headings, so that a
table of contents can link to them. Stored content is never changed.
"""
from __future__ import annotations

import re
from html import unescape

from django.utils.html import strip_tags
from django.utils.safestring import SafeString, mark_safe
from django.utils.text import slugify

from core.richtext.render import render_content

#: Fewer entries than this do not need an outline.
MIN_ENTRIES = 3

_H2 = re.compile(r"<h2(?P<attrs>[^>]*)>(?P<inner>.*?)</h2>", re.DOTALL | re.IGNORECASE)
_ID = re.compile(r"""\bid=["']([^"']+)["']""", re.IGNORECASE)

#: Ids the page frame uses itself.
_RESERVED = frozenset({"main-content", "featuresmodal", "toast-container"})


def _anchor(text: str, taken: set[str]) -> str:
    base = slugify(text)[:60].strip("-") or "section"
    anchor, number = base, 2
    while anchor in taken or anchor in _RESERVED:
        anchor, number = f"{base}-{number}", number + 1
    taken.add(anchor)
    return anchor


def with_anchors(value, taken: set[str]) -> tuple[SafeString, list[tuple[str, str]]]:
    """Sanitize ``value`` and give each ``h2`` an id; return HTML and entries."""
    entries: list[tuple[str, str]] = []

    def replace(match: re.Match) -> str:
        text = " ".join(unescape(strip_tags(match["inner"])).split())
        if not text:
            return match[0]
        existing = _ID.search(match["attrs"])
        if existing:
            taken.add(existing[1])
            entries.append((existing[1], text))
            return match[0]
        anchor = _anchor(text, taken)
        entries.append((anchor, text))
        return f'<h2 id="{anchor}"{match["attrs"]}>{match["inner"]}</h2>'

    return mark_safe(_H2.sub(replace, render_content(value))), entries


def build_outline(body, sections=()) -> dict:
    """
    The body with anchors, an anchor per section, and the entries of both.

    ``entries`` is empty when the text is too short to need an outline; the
    text is then rendered without extra ids.
    """
    taken: set[str] = set()
    html, entries = with_anchors(body, taken)
    outlined_sections = []
    for section in sections or ():
        anchor = _anchor(section.title or "", taken)
        if section.title:
            entries.append((anchor, section.title))
        outlined_sections.append({"anchor": anchor, "section": section})
    if len(entries) < MIN_ENTRIES:
        return {"body": render_content(body), "entries": [], "sections": outlined_sections}
    return {"body": html, "entries": entries, "sections": outlined_sections}
