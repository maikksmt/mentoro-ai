"""
The published structure around an editorial object's text.

``live_i18n`` freezes translated text and ``Comparison.live_entries`` freezes a
comparison's entries. Everything else a visitor sees - which tools a prompt or
use case lists, a guide's sections, their order and the linked items - used to
be read from the *current* rows, so saving a draft changed the public page at
once. ``live_structure`` closes that: it is written together with the text
snapshot when something is published, and the public views read it.

Shape::

    {"updated_at": "2026-01-31T12:00:00+00:00",
     "is_starter": false, "tools": [3, 7], "categories": [1], "tags": ["Marketing"],
     "sections": [{"id": 5, "i18n": {"en": {"title": ..., "body": ...}},
                   "items": [{"id": 9, "kind": "tool", "content_type": 12, "object_id": 3,
                              "url": "", "i18n": {"en": {"title": ..., "teaser": ...}}}]}]}

Tools and link targets are stored by id and resolved when the page is rendered:
they have their own public lifecycle, and freezing their names here would make
published pages drift away from the tool's own page.

The ids of sections and items are only there to line up published and draft
version for comparison; the public page does not look at them.

This module knows no concrete model and imports none, so ``core.models`` can
use it without a cycle.
"""
from __future__ import annotations

from django.db.models.fields.json import KeyTransform


def _translations(obj, fields: tuple[str, ...]) -> dict[str, dict[str, str]]:
    """Stored translation rows only - never a fallback language."""
    return {
        row["language_code"]: {name: row[name] or "" for name in fields}
        for row in obj.translations.values("language_code", *fields)
    }


def _section_text(section, *, keep_published_text: bool) -> dict:
    if keep_published_text and section.live_i18n:
        return {
            language: {name: text.get(name) or "" for name in ("title", "body")}
            for language, text in section.live_i18n.items()
        }
    return _translations(section, ("title", "body"))


def _section_snapshot(section, *, keep_published_text: bool) -> dict:
    return {
        "id": section.pk,
        "i18n": _section_text(section, keep_published_text=keep_published_text),
        "items": [
            {
                "id": item.pk,
                "kind": item.kind,
                "content_type": item.content_type_id,
                "object_id": item.object_id,
                "url": item.url,
                "i18n": _translations(item, ("title", "teaser")),
            }
            for item in section.items.order_by("order", "pk")
            if item.is_published
        ],
    }


def build_live_structure(obj, *, updated_at, keep_published_text: bool = False) -> dict:
    """
    Snapshot the currently *saved* structure of one editorial object.

    ``keep_published_text`` is for content published before this snapshot
    existed: its sections already carry their published text separately, and
    that - not a newer draft - is what visitors see.
    """
    snapshot: dict = {"updated_at": updated_at.isoformat()}
    if hasattr(type(obj), "is_starter"):
        snapshot["is_starter"] = obj.is_starter
    for name in ("tools", "categories"):
        # `Comparison.tools` runs through its entries, which have their own
        # snapshot (`live_entries`).
        relation = getattr(type(obj), name, None)
        if relation is not None and relation.through._meta.auto_created:
            snapshot[name] = list(getattr(obj, name).order_by("pk").values_list("pk", flat=True))
    if hasattr(type(obj), "tags"):
        snapshot["tags"] = sorted(obj.tags.names())
    if hasattr(type(obj), "sections"):
        snapshot["sections"] = [
            _section_snapshot(section, keep_published_text=keep_published_text)
            for section in obj.sections.order_by("order", "pk")
        ]
    return snapshot


def public_tools(obj) -> list:
    """The tools a visitor sees on ``obj``'s page: published membership,
    filtered by each tool's own public visibility."""
    snapshot = obj.live_structure
    if snapshot is None or "tools" not in snapshot:
        return list(obj.tools.public())
    return list(obj.tools.model.objects.public().filter(pk__in=snapshot["tools"]))


def live_relation_ids(obj, name: str) -> list:
    """Published ``tools``/``categories`` ids or ``tags`` names of one object."""
    snapshot = obj.live_structure
    if snapshot is None or name not in snapshot:
        return list(getattr(obj, name).values_list(_LEGACY_KEY[name], flat=True))
    return list(snapshot[name])


#: How the snapshot identifies a related row.
_LEGACY_KEY = {"tools": "pk", "categories": "pk", "tags": "name"}


def live_relation_sets(queryset, name: str) -> dict[int, set]:
    """
    :func:`live_relation_ids` for a whole queryset, ``{pk: ids}``.

    Two queries at most: one for the snapshots and one for the rows published
    before ``live_structure`` existed, whose current relations still are the
    published ones.
    """
    found: dict[int, set] = {}
    legacy = []
    rows = queryset.order_by().values_list("pk", KeyTransform(name, "live_structure"))
    for pk, values in rows:
        if values is None:
            legacy.append(pk)
        else:
            found[pk] = set(values)
    if legacy:
        found.update({pk: set() for pk in legacy})
        pairs = queryset.model.objects.filter(pk__in=legacy).order_by().values_list(
            "pk", f"{name}__{_LEGACY_KEY[name]}"
        )
        for pk, value in pairs:
            if value is not None:
                found[pk].add(value)
    return found
