"""
The library of blueprints: ready-made layout blocks for rich text.

The markup lives in ``templates/content/richtext_snippets/<key>.html`` and only
there. The dialog in the editor, the reference page in the Studio and the check
for forgotten example text all use :func:`blueprint_html`.

Every text in a blueprint tells the author what belongs there. It has to be
replaced before the content goes to review, except for the few :data:`LABELS`
that are meant to stay. The check compares texts instead of marking them in the
markup, because a marker would survive the author's edits.

To add a blueprint: write the template with translated texts, add it to
:data:`BLUEPRINTS`, translate the new strings and rebuild the stylesheet.
"""
from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cache
from html.parser import HTMLParser

from django.conf import settings
from django.template.loader import render_to_string
from django.utils import translation
from django.utils.translation import gettext, gettext_noop
from django.utils.translation import gettext_lazy as _

from core.richtext.render import render_content


@dataclass(frozen=True)
class Blueprint:
    #: name of the template, and what the browser tests refer to
    key: str
    category: str
    name: str
    #: when to use it
    description: str

    @property
    def has_image(self) -> bool:
        return self.category == "images"


CATEGORIES = {
    "images": _("Image and text"),
    "cards": _("Cards"),
    "columns": _("Columns"),
    "notices": _("Notices"),
    "boxes": _("Info boxes"),
    "lists": _("Lists"),
    "openers": _("Openers"),
}

BLUEPRINTS = (
    Blueprint("image_left_text_right", "images", _("Image left, text right"),
              _("Explains a picture or screenshot right beside it.")),
    Blueprint("image_right_text_left", "images", _("Image right, text left"),
              _("When the text matters more than the picture.")),
    Blueprint("image_top_text_bottom", "images", _("Image above, text below"),
              _("For diagrams and pictures that need the full width.")),
    Blueprint("cards_2col", "cards", _("Two cards with lists"),
              _("Puts two sides next to each other, such as pros and cons.")),
    Blueprint("cards_3col", "cards", _("Three cards"),
              _("Three equal points, such as benefits or options.")),
    Blueprint("cols_2", "columns", _("Two columns"),
              _("Two short texts that belong together, without a frame.")),
    Blueprint("cols_3", "columns", _("Three columns"),
              _("Three steps or aspects at a glance.")),
    Blueprint("cols_4", "columns", _("Four columns"),
              _("Four keywords with a very short explanation each.")),
    Blueprint("callout_note", "notices", _("Notice"),
              _("Background readers should know, without urgency.")),
    Blueprint("callout_tip", "notices", _("Tip, highlighted"),
              _("A tip that should catch the eye while skimming.")),
    Blueprint("callout_warning", "notices", _("Warning box"),
              _("Risks such as data loss, privacy or costs. Use it sparingly.")),
    Blueprint("infobox_tip", "boxes", _("Tip, framed"),
              _("A quieter tip that adds to the text.")),
    Blueprint("infobox_example", "boxes", _("Example box"),
              _("Sets a sample prompt or a situation apart from the explanation.")),
    Blueprint("infobox_key_takeaway", "boxes", _("Key takeaway box"),
              _("The most important sentence, at the end of a section.")),
    Blueprint("checklist", "lists", _("Checklist"),
              _("Things readers can tick off one after the other.")),
    Blueprint("icon_list", "lists", _("List with icons"),
              _("Several points with a heading and an explanation each.")),
    Blueprint("mini_hero", "openers", _("Mini hero"),
              _("Opens a new part of a long text. Not a replacement for a heading.")),
)

#: Texts of a blueprint that are finished as they are.
LABELS = (
    gettext_noop("Good to know"),
    gettext_noop("Tip"),
    gettext_noop("Warning"),
    gettext_noop("Example"),
    gettext_noop("Key takeaway"),
)

#: Example texts of earlier versions. A draft may still contain one, and it is
#: as unfinished as it was: add a text here whenever its wording changes.
FORMER_EXAMPLES = frozenset({"Beschreiben Sie, was das Bild zeigt"})

#: ``img/example.svg``, also under the hashed name of the static files storage.
_EXAMPLE_IMAGE = re.compile(r"/img/example(?:\.[0-9a-f]+)?\.svg(?:$|[?#])")
#: What the editor stores for "Image is decorative". An empty ``alt`` alone
#: does not say whether the author decided that or only cleared the field.
_DECORATIVE = {"presentation", "none"}
#: Values of a content payload that are plain text, whatever they look like.
_PLAIN = {"title", "slug", "persona", "label", "url", "tags"}
#: Formatting inside a sentence does not end it.
_INLINE = {"a", "b", "code", "em", "i", "s", "strong", "sub", "sup", "u"}


@cache
def blueprint_html(key: str, language: str) -> str:
    """The block with example texts in ``language``, in exactly the form the
    public page would show it."""
    with translation.override(language):
        return render_content(render_to_string(f"content/richtext_snippets/{key}.html").strip())


class _Texts(HTMLParser):
    def __init__(self, html: str):
        super().__init__()
        self.texts: list[str] = []
        self.descriptions: list[str] = []
        self.images: list[str] = []
        self.undescribed: list[str] = []
        self._open = ""
        self.feed(html)
        self.close()
        self._flush()

    def _flush(self) -> None:
        if text := " ".join(self._open.split()):
            self.texts.append(text)
        self._open = ""

    def handle_starttag(self, tag, attrs):
        if tag not in _INLINE:
            self._flush()
        if tag == "img":
            values = dict(attrs)
            source = values.get("src") or ""
            description = " ".join((values.get("alt") or "").split())
            self.images.append(source)
            self.descriptions.append(description)
            if not description and (values.get("role") or "").strip().lower() not in _DECORATIVE:
                self.undescribed.append(source)

    def handle_endtag(self, tag):
        if tag not in _INLINE:
            self._flush()

    def handle_data(self, data):
        self._open += data


@cache
def placeholder_texts() -> frozenset[str]:
    """Every example text and image description, in all languages, also former ones."""
    found: set[str] = set()
    for language, _name in settings.LANGUAGES:
        with translation.override(language):
            labels = {gettext(label) for label in LABELS}
        for blueprint in BLUEPRINTS:
            parsed = _Texts(blueprint_html(blueprint.key, language))
            # An icon is no text, even where Unicode calls it a letter (ℹ).
            texts = {text for text in parsed.texts if len(text) > 3}
            found |= (texts - labels) | set(parsed.descriptions)
    return frozenset(found) | FORMER_EXAMPLES


def count_placeholders(html) -> int:
    """How many example texts, images and image descriptions are still in
    ``html``."""
    if not html or "<" not in html:
        return 0
    parsed, known = _Texts(html), placeholder_texts()
    return (
        sum(text in known for text in (*parsed.texts, *parsed.descriptions))
        + sum(bool(_EXAMPLE_IMAGE.search(source)) for source in parsed.images)
    )


def undescribed_images(html) -> list[str]:
    """Addresses of the images in ``html`` that have neither a description nor
    the mark for decorative images."""
    return _Texts(html).undescribed if html and "<" in html else []


def _strings(value) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for name, child in value.items():
            if name not in _PLAIN:
                yield from _strings(child)
    elif isinstance(value, list):
        for child in value:
            yield from _strings(child)


def has_placeholders(payload: dict) -> bool:
    """For a whole content payload (``core.editorial_payload``): all languages,
    sections, links and comparison entries."""
    return any(count_placeholders(text) for text in _strings(payload))


def has_undescribed_images(payload: dict) -> bool:
    return any(undescribed_images(text) for text in _strings(payload))
