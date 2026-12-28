"""
A published prompt as text for the editor.

The library stores prompts as rich text. The editor works with plain text, so
paragraphs, headings, lists, tables, emphasis and code become Markdown, and
code keeps every space. The input is sanitized first
(:func:`core.richtext.render_content`); the result is text and never HTML.
"""
from __future__ import annotations

import re
from html.parser import HTMLParser

from core.richtext import render_content

_HEADINGS = {"h1": "#", "h2": "##", "h3": "###", "h4": "####", "h5": "#####", "h6": "######"}
_INLINE = {"strong": "**", "b": "**", "em": "*", "i": "*", "code": "`"}
_BLOCKS = {"p", "div", "blockquote", "figure", "figcaption", "section", "article", "table", "hr", *_HEADINGS}


class _Converter(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        #: Finished blocks and the gap before each: 1 line break or 2.
        self.blocks: list[tuple[int, str]] = []
        self.text = ""
        self.gap = 2
        self.prefix = ""
        self.lists: list[int | None] = []
        self.quotes = 0
        self.in_code_block = False
        self.links: list[tuple[str, int]] = []
        self.row: list[str] | None = None
        self.rows = 0

    # -- blocks ---------------------------------------------------------

    def _finish(self, gap: int = 2) -> None:
        if self.in_code_block:
            text = self.text.strip("\n")
        else:
            lines = [re.sub(r"[ \t]+", " ", line).strip() for line in self.text.split("\n")]
            text = "\n".join(lines).strip("\n")
        if text.strip():
            indent = " " * (len(self.prefix) if self.prefix else 0)
            text = self.prefix + text.replace("\n", "\n" + indent)
            if self.quotes:
                text = "\n".join(f"> {line}".rstrip() for line in text.split("\n"))
            self.blocks.append((self.gap, text))
            self.prefix = ""
            self.gap = gap
        elif not self.prefix:
            self.gap = max(self.gap, gap)
        self.text = ""

    def result(self) -> str:
        self._finish()
        joined = ""
        for gap, text in self.blocks:
            joined += ("\n" * gap if joined else "") + text
        return joined

    # -- parser events --------------------------------------------------

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "br":
            self.text += "\n"
        elif tag == "pre":
            self._finish()
            self.gap = 2
            self.in_code_block = True
        elif self.in_code_block:
            return
        elif tag in {"ul", "ol"}:
            self._finish()
            self.gap = 1 if self.lists else 2
            self.lists.append(1 if tag == "ol" else None)
        elif tag == "li" and self.lists:
            self._finish(gap=1)
            number = self.lists[-1]
            mark = "- " if number is None else f"{number}. "
            if number is not None:
                self.lists[-1] = number + 1
            self.prefix = "   " * (len(self.lists) - 1) + mark
        elif tag == "tr":
            self._finish(gap=1)
            self.row = []
        elif tag in {"td", "th"}:
            self.text = ""
        elif tag == "a":
            self.links.append((dict(attrs).get("href") or "", len(self.text)))
        elif tag == "img":
            self.text += dict(attrs).get("alt") or ""
        elif tag in _INLINE:
            self.text += _INLINE[tag]
        elif tag in _BLOCKS and self.row is None:
            # The first paragraph of a list item continues the line of its mark.
            self._finish()
            if tag == "blockquote":
                self.quotes += 1
            elif tag == "table":
                self.rows = 0
            elif tag == "hr":
                self.text = "---"
                self._finish()
            elif tag in _HEADINGS:
                self.prefix = f"{_HEADINGS[tag]} "

    def handle_endtag(self, tag: str) -> None:
        if tag == "pre":
            self._finish()
            self.in_code_block = False
        elif self.in_code_block:
            return
        elif tag in {"ul", "ol"} and self.lists:
            self._finish()
            self.prefix = ""
            self.lists.pop()
            self.gap = 1 if self.lists else 2
        elif tag == "li":
            self._finish(gap=1)
            self.prefix = ""
            self.gap = 1
        elif tag in {"td", "th"} and self.row is not None:
            self.row.append(re.sub(r"\s+", " ", self.text).strip().replace("|", "\\|"))
            self.text = ""
        elif tag == "tr" and self.row is not None:
            self._finish_row()
        elif tag == "table":
            self.gap = 2
        elif tag == "a" and self.links:
            href, start = self.links.pop()
            label = self.text[start:].strip()
            if href.startswith(("http://", "https://")) and href not in label:
                self.text += f" ({href})"
        elif tag in _INLINE:
            self._close_inline(_INLINE[tag])
        elif tag in _BLOCKS and self.row is None:
            self._finish()
            if tag == "blockquote" and self.quotes:
                self.quotes -= 1
            elif tag in _HEADINGS:
                self.prefix = ""

    def handle_data(self, data: str) -> None:
        # Line breaks in the source are spaces, except in code.
        self.text += data if self.in_code_block else re.sub(r"[\s\u00a0]+", " ", data)

    # -- helpers --------------------------------------------------------

    def _close_inline(self, mark: str) -> None:
        """"**word **" is no emphasis in Markdown: spaces belong outside."""
        start = self.text.rfind(mark)
        inner = self.text[start + len(mark):] if start != -1 else ""
        if not inner.strip():
            self.text = self.text[:start] + inner if start != -1 else self.text
            return
        tail = inner[len(inner.rstrip()):]
        head = inner[: len(inner) - len(inner.lstrip())]
        self.text = f"{self.text[:start]}{head}{mark}{inner.strip()}{mark}{tail}"

    def _finish_row(self) -> None:
        cells = self.row or []
        self.row = None
        self.text = "| " + " | ".join(cells) + " |"
        self.gap = 1 if self.rows else 2
        self._finish(gap=1)
        if not self.rows:
            self.text = "|" + " --- |" * len(cells)
            self._finish(gap=1)
        self.rows += 1


def prompt_text(html: str) -> str:
    """``html`` of a published prompt as Markdown."""
    converter = _Converter()
    converter.feed(str(render_content(html)))
    converter.close()
    return converter.result()
