"""
Where an image is used.

An image is embedded in text by its address, not by a foreign key, so finding
its uses means searching text: drafts, published snapshots, catalogue and
glossary, and - reported separately - older versions in the history.
"""
from __future__ import annotations

from html import escape
from urllib.parse import quote

from django.db.models import Q, TextField
from django.db.models.functions import Cast
from reversion.models import Version

from catalog.models import Category, Tool
from glossary.models import GlossaryTerm
from studio.content_types import STORED_MODELS

_RICHTEXT = ("intro", "body", "outro", "teaser", "summary", "pros", "cons", "special", "short_description",
             "long_description", "description")


def addresses(image) -> set[str]:
    """
    Every form in which a text can refer to ``image``.

    The path below ``MEDIA_URL`` is enough for the relative and the absolute
    address and for thumbnails, whose name contains it. Old names can hold
    spaces or umlauts, which end up percent-encoded in a text.
    """
    name = image.file.name if image.file else ""
    if not name:
        return set()
    found = {name, quote(name), escape(name), escape(quote(name))}
    if image.pk and image.canonical_url:
        # Below the language prefix, so any language's address matches.
        found.add("/filer/" + image.canonical_url.split("/filer/", 1)[-1])
    return found


def _contains(field: str, needles: set[str]) -> Q:
    condition = Q()
    for needle in needles:
        condition |= Q(**{f"{field}__contains": needle})
    return condition


def usages(image) -> list[str]:
    """Titles of everything whose draft or public version embeds ``image``."""
    needles = addresses(image)
    if not needles:
        return []
    found = []
    for model in STORED_MODELS.values():
        found += [str(obj) for obj in _content_with(model, needles)]
    for model in (Tool, Category):
        found += [str(obj) for obj in _translated_with(model, needles)]
    terms = GlossaryTerm.objects.filter(
        _contains("short_definition", needles) | _contains("long_definition", needles)
    )
    return found + [str(term) for term in terms]


def authors_using(image) -> list:
    """The distinct authors of editorial content embedding ``image``."""
    needles = addresses(image)
    found = {obj.author for model in STORED_MODELS.values() for obj in _content_with(model, needles) if obj.author}
    return sorted(found, key=lambda author: author.pk)


def _translated_with(model, needles):
    condition = _text_condition(model, "", needles)
    return model.objects.order_by("pk").filter(pk__in=model.objects.filter(condition).values("pk"))


def _text_condition(model, path: str, needles) -> Q:
    condition = Q()
    for name in _RICHTEXT:
        if name in model._parler_meta.get_translated_fields():
            condition |= _contains(f"{path}translations__{name}", needles)
    return condition


def _content_with(model, needles):
    condition = _text_condition(model, "", needles)
    snapshots = {name: name for name in ("live_i18n", "live_structure", "live_entries") if hasattr(model, name)}
    if hasattr(model, "sections"):
        section = model._meta.get_field("sections").related_model
        condition |= _text_condition(section, "sections__", needles)
        condition |= _text_condition(
            section._meta.get_field("items").related_model, "sections__items__", needles
        )
        # Guides published before `live_structure` keep their text here.
        snapshots["section_live"] = "sections__live_i18n"
    if hasattr(model, "tool_entries"):
        condition |= _text_condition(
            model._meta.get_field("tool_entries").related_model, "tool_entries__", needles
        )
    manager = model._default_manager.order_by()
    queryset = manager.annotate(**{f"{name}_text": Cast(field, TextField()) for name, field in snapshots.items()})
    for name in snapshots:
        condition |= _contains(f"{name}_text", needles)
    return manager.filter(pk__in=queryset.filter(condition).values("pk")).order_by("pk")


def usages_in_history(image) -> int:
    """How many stored versions embed ``image``. Restoring one of them after
    the image was deleted would leave a gap in the text."""
    needles = addresses(image)
    return Version.objects.filter(_contains("serialized_data", needles)).count() if needles else 0
