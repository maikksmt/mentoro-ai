"""
Detailed explanations: rich text today, anything before the editor came.

Stored are plain text with line breaks, HTML, and most of all a mixture: a
sentence without a paragraph, followed by a list. ``linebreaks`` put a
paragraph around the whole, list included, which is no valid HTML, and around
paragraphs that were already there.

:func:`with_paragraphs` gives loose text its paragraphs and leaves the rest as
it is. The public page and the editor both use it, so an author sees what
readers see. Nothing in the database has to change for that.
"""
from __future__ import annotations

import re
from html.entities import html5
from html.parser import HTMLParser

from django.utils.safestring import SafeString, mark_safe

from core.richtext import render_page_content

_BLOCKS = frozenset(
    ["address", "article", "aside", "blockquote", "details", "div", "dl", "fieldset", "figure", "footer", "form", "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr", "main", "nav", "ol", "p", "pre", "section", "table", "ul"]
)
#: Next to these, spaces and line breaks mean nothing.
_SPACED = _BLOCKS | frozenset(["br", "figcaption", "li", "tbody", "td", "tfoot", "th", "thead", "tr"])
_VOID = frozenset(["br", "hr", "img", "input", "source", "wbr"])
_SAME_TAG = {"b": "strong", "i": "em"}
#: A tag, or an empty line between two paragraphs of plain text.
_TAG_OR_GAP = re.compile(r"<(/?)([a-zA-Z][a-zA-Z0-9]*)[^>]*>|\n[^\S\n]*\n\s*")
_BREAK = re.compile(r"(<br\b[^>]*>)[^\S\n]*\n|\n")
_ENTITY = re.compile(r"&([a-zA-Z][a-zA-Z0-9]*;)")


class _Split(HTMLParser):
    """Cuts a text into blocks, kept as they are, and loose text between."""

    def __init__(self, html: str) -> None:
        super().__init__(convert_charrefs=False)
        self.html = html
        self.pieces: list[str] = []
        self.changed = False
        self._start = 0
        #: Names of the open block elements, outermost first.
        self._open: list[str] = []
        self._lines = [0]
        for line in html.split("\n"):
            self._lines.append(self._lines[-1] + len(line) + 1)
        self.feed(html)
        self.close()
        if self._open:
            self.pieces.append(html[self._start:])
        else:
            self._loose(len(html))

    def _here(self) -> int:
        line, column = self.getpos()
        return self._lines[line - 1] + column

    def _loose(self, end: int) -> None:
        if text := self.html[self._start:end].strip():
            self.pieces.append(_paragraphs(text))
            self.changed = True
        self._start = end

    def handle_starttag(self, tag, attrs):
        if tag not in _BLOCKS:
            return
        here = self._here()
        if self._open == ["p"]:
            # As a browser does it: a block ends the paragraph it stands in.
            self.pieces.append(self.html[self._start:here].rstrip() + "</p>")
            self._open.clear()
            self._start = here
            self.changed = True
        elif not self._open:
            self._loose(here)
        if tag not in _VOID:
            self._open.append(tag)
        elif not self._open:
            self._end_block(here + len(self.get_starttag_text() or ""))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if tag not in _BLOCKS:
            return
        here = self._here()
        after = self.html.find(">", here) + 1 or len(self.html)
        if tag in self._open:
            while self._open.pop() != tag:
                pass
            if not self._open:
                self._end_block(after)
        elif not self._open:
            # Left over from a paragraph that ended earlier.
            self._loose(here)
            self._start = after
            self.changed = True

    def _end_block(self, end: int) -> None:
        self.pieces.append(self.html[self._start:end])
        self._start = end


def _paragraphs(text: str) -> str:
    """Loose text as paragraphs. A gap inside an element ("<em>one, empty
    line, two</em>") is no place to cut."""
    parts, start, depth = [], 0, 0
    for match in _TAG_OR_GAP.finditer(text):
        name = match[2]
        if name is None:
            if depth == 0:
                parts.append(text[start:match.start()])
                start = match.end()
        elif name.lower() not in _VOID:
            depth = max(0, depth - 1) if match[1] else depth + 1
    parts.append(text[start:])
    return "\n".join(
        f"<p>{_BREAK.sub(lambda found: found[1] or '<br>', part.strip())}</p>" for part in parts if part.strip()
    )


def with_paragraphs(text: str) -> str:
    """``text`` with every sentence inside a block. Complete HTML comes back
    unchanged. Does not sanitize."""
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    split = _Split(text)
    return "\n".join(split.pieces) if split.changed else text


def explanation_html(text: str) -> SafeString:
    """What visitors see."""
    # Sanitized first: only paragraphs and line breaks are added to it, and an
    # empty paragraph the sanitizer closed on its own is taken away.
    return mark_safe(with_paragraphs(render_page_content(text)).replace("<p></p>", ""))  # nosec B308 B703  # sanitized above


def _as_letter(match: re.Match) -> str:
    """The character an entity stands for, if it can be nothing but text.

    Every character with a meaning in HTML is ASCII, whatever its entity is
    called: "&lt;", "&LT;" and "&nvlt;" all begin with "<". Spaces and invisible
    characters stay as well, an author could not tell them apart."""
    character = html5.get(match[1], "")
    is_text = character.isprintable() and not any(char.isascii() or char.isspace() for char in character)
    return character if character and is_text else match[0]


def readable_entities(html: str) -> str:
    """The editor writes "&uuml;". As a letter it can be found by the search.
    Never turns text into markup."""
    return _ENTITY.sub(_as_letter, html)


class _Content(HTMLParser):
    """The words and elements of a text without the way they are written down."""

    def __init__(self, html: str) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list = []
        self._preformatted = 0
        self.feed(html)
        self.close()

    def _tag(self, *part):
        # Space next to a block is how the source is laid out, not content.
        if part[1] in _SPACED and self.parts and isinstance(self.parts[-1], str):
            self.parts[-1] = self.parts[-1].rstrip(" ")
            if not self.parts[-1]:
                self.parts.pop()
        self.parts.append(part)

    def handle_starttag(self, tag, attrs):
        self._preformatted += tag == "pre"
        self._tag("open", _SAME_TAG.get(tag, tag), tuple(sorted(attrs)))

    def handle_endtag(self, tag):
        self._preformatted -= tag == "pre"
        if tag not in _VOID:
            self._tag("close", _SAME_TAG.get(tag, tag))

    def handle_data(self, data):
        if not self._preformatted:
            data = re.sub(r"[ \t\n\r\f]+", " ", data)
            before = self.parts[-1] if self.parts else ("open", "p")
            if not isinstance(before, str) and before[1] in _SPACED:
                data = data.lstrip(" ")
        if data:
            self.parts.append(data)


def same_content(one: str, other: str) -> bool:
    """Whether the editor only wrote the same text down differently."""
    return _Content(one).parts == _Content(other).parts
