"""
The single canonical definition of the public rich-text sanitization
contract for MentoroAI.

Every server-side surface that renders author-authored rich text (the
``richtext`` template filter and the Beta 11.1 readonly-admin display
methods that delegate to it) is bound by exactly this contract: the set of
allowed HTML tags, the per-tag allowed attributes, the allowed URL
protocols, and the allowed inline-CSS properties.

The lists are the ones the website has always had. The sanitizer that applies
them is :mod:`core.richtext.render`; until December 2026 that was bleach, now it
is nh3 (docs/RICHTEXT.md).

Two entries need an explanation:

* ``"data-*"`` / ``"aria-*"`` in :data:`ALLOWED_ATTRIBUTES` are literal
  attribute names, not wildcards: ``data-foo`` and ``aria-label`` are *removed*.
  Do not turn them into ``generic_attribute_prefixes`` of nh3 by accident.
* ``"data"`` in :data:`ALLOWED_PROTOCOLS` is meant for embedded images. The
  renderer accepts it for ``<img src>`` only, never for a link.

This module contains only pure data. It must not
import Django templates, models, settings, the active language, request
objects, or any TinyMCE-specific syntax - those belong to later slices that
*consume* this contract.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

#: Allowed HTML tags. Copied verbatim (same members, same order) from the
#: pre-Beta-11.2 ``content.templatetags.richtext.ALLOWED_TAGS``.
ALLOWED_TAGS = [
    "p",
    "br",
    "hr",
    "blockquote",
    "pre",
    "code",
    "span",
    "h2",
    "h3",
    "h4",
    "h5",
    "ul",
    "ol",
    "li",
    "strong",
    "em",
    "u",
    "s",
    "sub",
    "sup",
    "b",
    "i",
    "a",
    "img",
    "figure",
    "figcaption",
    "table",
    "thead",
    "tbody",
    "tr",
    "th",
    "td",
    "div",
    "section",
    "article",
    "header",
    "footer",
    "nav",
]

#: Allowed attributes per tag (``"*"`` = every tag). Copied verbatim from
#: the pre-Beta-11.2 contract. NOTE: ``"data-*"`` / ``"aria-*"`` are literal
#: names, not wildcards - see the module docstring.
ALLOWED_ATTRIBUTES = {
    "*": ["class", "id", "style", "data-*", "aria-*"],
    "a": ["href", "title", "rel", "target"],
    "img": ["src", "alt", "title", "width", "height", "loading"],
    "table": ["border", "cellpadding", "cellspacing"],
    "th": ["colspan", "rowspan"],
    "td": ["colspan", "rowspan"],
}

#: Allowed URL protocols. ``"data"`` counts for images only (see module docstring).
ALLOWED_PROTOCOLS = ["http", "https", "mailto", "data"]

#: Allowed inline-CSS properties.
ALLOWED_CSS_PROPERTIES = [
    # Textdarstellung
    "color",
    "background-color",
    "text-align",
    "font-weight",
    "font-style",
    "text-decoration",
    "line-height",
    "letter-spacing",

    # Abstände
    "margin",
    "margin-top",
    "margin-right",
    "margin-bottom",
    "margin-left",
    "padding",
    "padding-top",
    "padding-right",
    "padding-bottom",
    "padding-left",

    # Größen
    "width",
    "height",
    "max-width",

    # Rahmen
    "border",
    "border-width",
    "border-style",
    "border-color",
    "border-radius",

    # Bilder
    "object-fit",

    # Tabellen
    "border-collapse",
    "border-spacing",
    "vertical-align",

    # Sonstiges (sicher)
    "display",  # inline, block – unkritisch
    "opacity",  # unkritisch
]


@dataclass(frozen=True)
class RichtextContract:
    """
    Immutable, machine-readable view of the canonical contract.

    Bundles the four allow-lists as immutable structures so a later slice
    (e.g. Beta 11.3's TinyMCE ``valid_elements`` adapter) can read one
    authoritative source instead of re-deriving it. It is derived from the
    module-level lists above, which remain the values the renderer actually
    hands to the sanitizer - so there is a single source of truth, not a parallel
    one. This class deliberately carries no TinyMCE syntax and no behaviour.
    """

    tags: tuple[str, ...]
    attributes: Mapping[str, tuple[str, ...]]
    protocols: tuple[str, ...]
    css_properties: tuple[str, ...]


#: The canonical contract as an immutable value object.
RICHTEXT_CONTRACT = RichtextContract(
    tags=tuple(ALLOWED_TAGS),
    attributes=MappingProxyType(
        {tag: tuple(attrs) for tag, attrs in ALLOWED_ATTRIBUTES.items()}
    ),
    protocols=tuple(ALLOWED_PROTOCOLS),
    css_properties=tuple(ALLOWED_CSS_PROPERTIES),
)
