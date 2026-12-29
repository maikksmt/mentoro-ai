"""
Smaller copies of the images authors upload.

An upload may have 5 MB and 50 megapixels; a text column is 640 pixels wide. For
every image in the library there are at most two WebP copies, made once when it is uploaded
(or by ``build_image_variants`` for older ones) and never by a visitor's request.
They lie beside the original, whose name nobody can guess, and go with it. The
original is not changed.
"""
from __future__ import annotations

import logging
from io import BytesIO
from pathlib import PurePosixPath
from typing import NamedTuple

from django.core.exceptions import SuspiciousFileOperation
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from PIL import Image, ImageOps, UnidentifiedImageError

logger = logging.getLogger(__name__)

#: One for the column on ordinary screens and for small phones, one for the column at double and phones
#: at triple density.
WIDTHS = (640, 1280)
QUALITY = 82
FORMATS = {"JPEG", "PNG", "WEBP"}
#: A copy has to be worth a file: smaller than the original by a tenth and by 8 KB.
MAX_SHARE = 0.9
MIN_SAVING = 8 * 1024


class Picture(NamedTuple):
    width: int
    height: int
    #: ``(width, name)`` of every copy, the smallest first
    copies: tuple[tuple[int, str], ...]


def variant_name(name: str, width: int) -> str:
    path = PurePosixPath(name)
    # With the extension, so that a.jpg and a.png do not share copies.
    return str(path.with_name(f"{path.name}.w{width}.webp"))


def _names(name: str) -> list[str]:
    return [variant_name(name, width) for width in WIDTHS]


def _upright_size(image: Image.Image) -> tuple[int, int]:
    # Phones store pictures lying on their side, with a note how to turn them.
    width, height = image.size
    return (height, width) if image.getexif().get(0x0112) in {5, 6, 7, 8} else (width, height)


#: What is known about files that have copies. Names are never used twice, so nothing
#: here gets outdated; one process of the server holds a few kilobytes.
_known: dict[str, Picture] = {}
_KNOWN_LIMIT = 2000


def picture(name: str) -> Picture | None:
    """Size and copies of a stored image; None if it cannot be read."""
    if name in _known:
        return _known[name]
    try:
        with default_storage.open(name) as file, Image.open(file) as image:
            if image.format not in FORMATS:
                return None
            width, height = _upright_size(image)
        copies = tuple(
            (min(limit, width), copy)
            for limit, copy in zip(WIDTHS, _names(name), strict=True)
            if default_storage.exists(copy)
        )
    except (OSError, SuspiciousFileOperation, UnidentifiedImageError, ValueError, Image.DecompressionBombError):
        return None
    found = Picture(width, height, copies)
    if copies and len(_known) < _KNOWN_LIMIT:
        _known[name] = found
    return found


def build(name: str) -> int:
    """Make the missing copies of a stored image. Returns the bytes they need."""
    if all(default_storage.exists(copy) for copy in _names(name)):
        return 0
    size = default_storage.size(name)
    written = 0
    with default_storage.open(name) as file, Image.open(file) as image:
        if image.format not in FORMATS or getattr(image, "is_animated", False):
            return 0
        widest = _upright_size(image)[0]
        profile = image.info.get("icc_profile")
        # JPEG can be read at a fraction of its size, which saves most of the memory.
        image.draft(None, (WIDTHS[-1], WIDTHS[-1]))
        whole = ImageOps.exif_transpose(image)
        whole = whole.convert("RGBA" if whole.has_transparency_data else "RGB")
        # From wide to narrow: each copy is made from the last one.
        for width in sorted({min(limit, widest) for limit in WIDTHS}, reverse=True):
            copy = variant_name(name, next(limit for limit in WIDTHS if limit >= width))
            whole.thumbnail((width, whole.height), Image.Resampling.LANCZOS)
            content = BytesIO()
            whole.save(content, "WEBP", quality=QUALITY, method=4, **({"icc_profile": profile} if profile else {}))
            if content.tell() <= min(size * MAX_SHARE, size - MIN_SAVING) and not default_storage.exists(copy):
                default_storage.save(copy, ContentFile(content.getvalue()))
                written += content.tell()
    _known.pop(name, None)
    return written


def build_quietly(name: str) -> int:
    """The same, for places where a failure must not stop anything: without
    copies the original is delivered, as before."""
    try:
        return build(name)
    except Exception:
        logger.warning("No smaller copies of %s", name, exc_info=True)
        return 0


def remove(name: str) -> None:
    for copy in _names(name):
        default_storage.delete(copy)
    _known.pop(name, None)
