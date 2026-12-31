"""
The single canonical server-side rich-text renderer.

``render_content(value)`` is the one function that turns stored,
author-authored rich text into HTML that is safe to place into the page. It
applies the contract of :mod:`core.richtext.contract` with nh3, which parses HTML
as browsers do. What that means for stored texts is described in
``docs/RICHTEXT.md`` and pinned by ``core/tests/test_richtext_contract.py``.

Guarantees:

* uses only the canonical contract; defines no allow-list of its own
* what it returns comes straight out of the strict sanitizer, nothing is edited
  afterwards
* deterministic and idempotent: ``render_content(render_content(v)) ==
  render_content(v)``
* mutates no input, runs no database query, reads no active language and no
  settings, performs no URL rewriting
* adds no classes, ids or attributes
* returns a Django :class:`~django.utils.safestring.SafeString`; only the
  already-sanitized result is ever marked safe - raw input is never passed
  through ``mark_safe``.
"""
from __future__ import annotations

import re

import nh3
import tinycss2
from django.utils.safestring import SafeString, mark_safe

from core.richtext.contract import (
    ALLOWED_ATTRIBUTES,
    ALLOWED_CSS_PROPERTIES,
    ALLOWED_PROTOCOLS,
    ALLOWED_TAGS,
)
from core.text import BLOCK_TAGS, clean_keeping_text

_CSS_PROPERTIES = frozenset(ALLOWED_CSS_PROPERTIES)
#: Browsers ignore spaces in front of an address, and line breaks and tabs within it.
_IGNORED_IN_ADDRESSES = re.compile(r"[\t\n\r ]+")
#: No address needs one of these, and programs disagree about what they mean.
_CONTROL_CHARACTER = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _is_damaged(values) -> bool:
    """Whether a CSS value is one that browsers ignore, such as an open quote."""
    return any(
        value.type == "error" or _is_damaged(getattr(value, "arguments", None) or getattr(value, "content", None) or ())
        for value in values
    )


def _style(css: str) -> str:
    """The declarations of a ``style`` attribute whose property is allowed.

    nh3 could filter them too, but writes them differently, and its rules for
    values had to be corrected twice in 2026.
    """
    kept = []
    for token in tinycss2.parse_declaration_list(css):
        if token.type == "declaration":
            if token.lower_name in _CSS_PROPERTIES and not _is_damaged(token.value):
                kept.append(token)
        elif token.type in ("comment", "whitespace") and kept and kept[-1].type != token.type:
            kept.append(token)
    return tinycss2.serialize(kept).strip()


def _attribute(tag: str, name: str, value: str) -> str | None:
    """The value as it may stay, or ``None`` to remove the attribute."""
    if name == "style":
        return _style(value)
    if name in ("href", "src"):
        if _CONTROL_CHARACTER.search(value):
            return None
        if name == "href" and _IGNORED_IN_ADDRESSES.sub("", value).lower().startswith("data:"):
            return None
    return value


def _cleaner(extra_tags: frozenset[str]) -> nh3.Cleaner:
    everywhere = set(ALLOWED_ATTRIBUTES["*"])
    return nh3.Cleaner(
        tags={*ALLOWED_TAGS, *extra_tags},
        # By name for each tag instead of "*", so that ``extra_tags`` get none. "*"
        # has to be there and empty: without it nh3 allows "title" and "lang" everywhere.
        attributes={"*": set(), **{tag: everywhere | set(ALLOWED_ATTRIBUTES.get(tag, ())) for tag in ALLOWED_TAGS}},
        attribute_filter=_attribute,
        url_schemes=set(ALLOWED_PROTOCOLS),
        # The text of a removed element stays, as text.
        clean_content_tags=set(),
        # "rel" is an allowed attribute; core.richtext.links adds what is missing.
        link_rel=None,
    )


#: Block elements that are not allowed, for example ``h1``.
_REMOVED_BLOCKS = BLOCK_TAGS - set(ALLOWED_TAGS)
_REMOVED_BLOCK_TAG = re.compile(rf"<(/?)(?:{'|'.join(sorted(_REMOVED_BLOCKS))})>")
_KEEPING_BLOCKS = _cleaner(_REMOVED_BLOCKS)
_STRICT = _cleaner(frozenset())


def _line_break(tag: re.Match[str]) -> str:
    return "" if tag[1] or not tag.start() else "\n"


def render_content(value) -> SafeString:
    """
    Sanitize ``value`` against the canonical rich-text contract and return
    it as a ``SafeString``.

    Falsy input (``None``, ``""``, and other falsy values) yields an empty
    ``SafeString``. The first pass finds the block elements that have to go and
    leaves a line break in their place, so that no words are glued together. Its
    result goes nowhere else. What is returned comes from the strict one, repeated
    in the rare case that broken HTML has not settled yet.
    """
    if not value:
        return mark_safe("")  # nosec B308
    html = _REMOVED_BLOCK_TAG.sub(_line_break, clean_keeping_text(value, _KEEPING_BLOCKS))
    for _attempt in range(4):
        before, html = html, _STRICT.clean(html)
        if html == before:
            break
    return mark_safe(html)  # nosec B308 B703  # result of the sanitizer
