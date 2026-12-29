"""
Outline of a long text, built while a page renders.

``render_content`` stays the only place that sanitizes; this module works on
its result and only adds or replaces the ``id`` of second-level headings, so
that a table of contents can link to them. Stored content is never changed.

An id that an author set keeps working: it is replaced only where it could not
be a target anyway, because an earlier element has the same one, or where the
page needs it for itself.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from html import escape
from html.parser import HTMLParser

from django.utils.safestring import SafeString, mark_safe
from django.utils.text import slugify

from core.richtext.links import render_page_content

#: Fewer entries than this do not need an outline.
MIN_ENTRIES = 3

#: Ids of the page around the text. Scripts and labels look them up, so a
#: heading must not answer in their place. ``test_reading_pages`` compares the
#: list with a rendered page.
RESERVED_IDS = frozenset(
    {
        "explained-terms",
        "features-dialog-title",
        "featuresmodal",
        "footer-categories-heading",
        "footer-explore-heading",
        "footer-legal-heading",
        "footer-starter-heading",
        "github-logo",
        "global-search-link",
        "klaro",
        "language-menu",
        "language-trigger",
        "main-content",
        "mobile-nav-dropdown",
        "mobile-nav-menu",
        "mobile-nav-scrim",
        "mobile-nav-trigger",
        "more-about-term",
        "reading-switch-label",
        "related-terms",
        "term-note",
        "term-note-template",
        "term-note-text",
        "term-note-title",
        "toast-container",
        "user-menu",
        "user-menu-trigger",
        # Not an element: every browser scrolls to the start of the page.
        "top",
    }
)


@dataclass(slots=True)
class _Heading:
    """One ``h2`` of a text and where its start tag stands."""

    start: int
    end: int
    attrs: list[tuple[str, str | None]]
    #: The author's id, if this is the first element that has it.
    own_id: str | None
    parts: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return " ".join("".join(self.parts).split())


class _Scan(HTMLParser):
    """Reads the ids and second-level headings of one sanitized text."""

    def __init__(self, html: str, seen: Iterable[str] = ()) -> None:
        super().__init__(convert_charrefs=True)
        self.ids: set[str] = set(seen)
        self.headings: list[_Heading] = []
        self._open: _Heading | None = None
        self._line_starts = [0]
        for line in html.split("\n"):
            self._line_starts.append(self._line_starts[-1] + len(line) + 1)
        self.feed(html)
        self.close()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        own_id = next((value for name, value in attrs if name == "id" and value), None)
        if tag == "h2":
            line, column = self.getpos()
            start = self._line_starts[line - 1] + column
            self._open = _Heading(
                start=start,
                end=start + len(self.get_starttag_text() or ""),
                attrs=attrs,
                own_id=own_id if own_id not in self.ids else None,
            )
            self.headings.append(self._open)
        if own_id:
            self.ids.add(own_id)

    def handle_endtag(self, tag: str) -> None:
        if tag == "h2":
            self._open = None

    def handle_data(self, data: str) -> None:
        if self._open:
            self._open.parts.append(data)


def _new_anchor(text: str, taken: set[str]) -> str:
    base = slugify(text)[:60].strip("-") or "section"
    anchor, number = base, 2
    while anchor in taken:
        anchor, number = f"{base}-{number}", number + 1
    taken.add(anchor)
    return anchor


def _start_tag(heading: _Heading, anchor: str) -> str:
    others = "".join(
        f' {name}="{escape(value or "")}"' for name, value in heading.attrs if name != "id"
    )
    return f'<h2 id="{escape(anchor)}"{others}>'


def build_outline(body, sections=(), *, before=None, after=None) -> dict:
    """
    The body with anchors, an anchor per section, and the entries of both.

    ``before`` and ``after`` are the other texts of the page. Their ids count
    as well: no anchor may repeat one, wherever on the page it stands.

    ``entries`` is empty when the text is too short to need an outline; the
    text is then rendered without extra ids.
    """
    html = render_page_content(body)
    section_bodies = [render_page_content(section.body, below_fold=True) for section in sections or ()]

    first = _Scan(render_page_content(before)).ids
    scan = _Scan(html, seen=first)
    taken = scan.ids | RESERVED_IDS
    for other in (*section_bodies, render_page_content(after)):
        taken |= _Scan(other).ids

    entries: list[tuple[str, str]] = []
    edits: list[tuple[_Heading, str]] = []
    for heading in scan.headings:
        if not heading.text:
            continue
        anchor = heading.own_id
        if anchor is None or anchor in RESERVED_IDS:
            anchor = _new_anchor(heading.text, taken)
            edits.append((heading, anchor))
        entries.append((anchor, heading.text))

    outlined_sections = []
    for section, section_body in zip(sections or (), section_bodies, strict=True):
        anchor = _new_anchor(section.title or "", taken)
        if section.title:
            entries.append((anchor, section.title))
        outlined_sections.append({"anchor": anchor, "section": section, "body": section_body})

    if len(entries) < MIN_ENTRIES:
        # No new ids, but one that is taken is still replaced.
        entries = []
        edits = [edit for edit in edits if any(name == "id" for name, _value in edit[0].attrs)]
    return {"body": _edited(html, edits), "entries": entries, "sections": outlined_sections}


def _edited(html: str, edits: list[tuple[_Heading, str]]) -> SafeString:
    """Sanitized HTML, and start tags whose values were escaped again."""
    pieces: list[str] = []
    position = 0
    for heading, anchor in edits:
        pieces += (html[position : heading.start], _start_tag(heading, anchor))
        position = heading.end
    return mark_safe("".join((*pieces, html[position:])))  # nosec B308 B703  # sanitized, values escaped
