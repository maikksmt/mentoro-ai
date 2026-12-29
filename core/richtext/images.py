"""
Images in a text, delivered in a suitable size.

Like :mod:`core.richtext.links` this works on the sanitized result while a page is
rendered; stored content is never changed. Images from the library get their size, so that the
text does not jump while they load, and the smaller copies the browser may
choose from. The first image of a text can be the largest thing on the screen
and loads at once, all further ones when they come near it.
"""
from __future__ import annotations

from html import escape, unescape
from urllib.parse import quote, unquote, urlsplit

from django.conf import settings
from django.core.files.storage import default_storage

from core.image_variants import picture

#: A little more than the reading column (`.reading-column` in input.css).
COLUMN = "41rem"


def _stored_name(address: str) -> str | None:
    """The file of an address below ``MEDIA_URL`` on this website."""
    try:
        parts = urlsplit(address)
    except ValueError:
        return None
    if parts.netloc and parts.netloc != urlsplit(settings.SITE_URL).netloc:
        return None
    if not parts.path.startswith(settings.MEDIA_URL):
        return None
    return unquote(parts.path.removeprefix(settings.MEDIA_URL)) or None


def image_attributes(attributes: dict[str, str], *, at_once: bool) -> dict[str, str]:
    """``attributes`` as the sanitizer wrote them, with what is missing. What the
    author has set stays."""
    name = _stored_name(unescape(attributes.get("src", "")))
    if name is None:
        return attributes
    added = {"decoding": "async"}
    if not at_once:
        added["loading"] = "lazy"
    found = picture(name)
    if found:
        # A class that limits the height keeps the proportions only without a fixed width.
        if not {"width", "height"} & set(attributes) and "max-h-" not in attributes.get("class", ""):
            added |= {"width": str(found.width), "height": str(found.height)}
        if found.copies:
            shown = attributes.get("width", "")
            widest = min(found.width, int(shown)) if shown.isdecimal() and int(shown) else found.width
            choices = [f"{escape(default_storage.url(copy))} {width}w" for width, copy in found.copies]
            if found.copies[-1][0] < min(found.width, 1280):
                # The largest copy was not worth it, so the original serves large screens.
                choices.append(f"{escape(quote(unquote(unescape(attributes['src'])), safe='/:'))} {found.width}w")
            added |= {
                "srcset": ", ".join(choices),
                "sizes": f"(min-width: 48rem) min({COLUMN}, {widest}px), min(100vw, {widest}px)",
            }
    return {**added, **attributes}
