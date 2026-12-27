"""
A canonical picture of an editorial object's *content*, and its fingerprint.

Two questions are answered with it, for all four editorial types alike:

* "Is this still what was submitted for review?" - the fingerprint is stored on
  submit and compared on approve and publish (``core.editorial_actions``).
* "Has somebody else saved in the meantime?" - the editor and the review page
  carry it as a token (``core.editorial_content``, ``core.editorial_workflow``).

Only content enters it: translated text, relations, sections, items and
comparison entries. Workflow state, timestamps, live snapshots and the derived
``public_slug`` do not, so a status change never looks like an edit.

Prompt keeps its own, older payload contract (``prompts.review_payload``) for
the review binding; the token comparison works on this one for every type.
"""
from __future__ import annotations

from core.review_binding import fingerprint_review_payload

SCHEMA = "editorial-content-v1"

#: ``public_slug`` is written by publishing, not by an author.
_DERIVED_FIELDS = frozenset({"public_slug"})


def translated_field_names(model) -> tuple[str, ...]:
    return tuple(
        name for name in model._parler_meta.get_translated_fields() if name not in _DERIVED_FIELDS
    )


def _translations(obj) -> list[dict]:
    fields = translated_field_names(type(obj))
    return list(obj.translations.order_by("language_code").values("language_code", *fields))


def _ids(manager) -> list[int]:
    return sorted(manager.values_list("pk", flat=True))


def _guide_sections(guide) -> list[dict]:
    return [
        {
            "id": section.pk,
            "translations": _translations(section),
            "items": [
                {
                    "id": item.pk,
                    "kind": item.kind,
                    "content_type": item.content_type_id,
                    "object_id": item.object_id,
                    "url": item.url,
                    "is_published": item.is_published,
                    "translations": _translations(item),
                }
                for item in section.items.order_by("order", "pk")
            ],
        }
        for section in guide.sections.order_by("order", "pk")
    ]


def _comparison_entries(comparison) -> list[dict]:
    return [
        {"id": entry.pk, "tool": entry.tool_id, "translations": _translations(entry)}
        for entry in comparison.tool_entries.order_by("position", "pk")
    ]


def build_editorial_payload(obj) -> dict:
    """Read the stored content of ``obj``. Always from the database rows, never
    from cached translations or in-memory changes."""
    model = obj._meta.concrete_model
    payload = {
        "schema": SCHEMA,
        "type": model._meta.label_lower,
        "translations": _translations(obj),
    }
    if hasattr(model, "is_starter"):
        payload["is_starter"] = model._default_manager.values_list(
            "is_starter", flat=True
        ).get(pk=obj.pk)
    if hasattr(model, "tool_entries"):
        payload["entries"] = _comparison_entries(obj)
    else:
        payload["tools"] = _ids(obj.tools)
    if hasattr(model, "categories"):
        payload["categories"] = _ids(obj.categories)
    if hasattr(model, "tags"):
        payload["tags"] = sorted(obj.tags.names())
    if hasattr(model, "sections"):
        payload["sections"] = _guide_sections(obj)
    return payload


def payload_from_live(obj) -> dict:
    """The *published* content in the same shape, for comparing it with the
    draft. Relations a legacy publication never froze are left out."""
    model = obj._meta.concrete_model
    fields = translated_field_names(model)
    structure = obj.live_structure or {}
    payload = {
        "schema": SCHEMA,
        "type": model._meta.label_lower,
        "translations": [
            {"language_code": language, **{name: text.get(name) or "" for name in fields}}
            for language, text in sorted((obj.live_i18n or {}).items())
        ],
    }
    for name in ("is_starter", "tools", "categories", "tags"):
        if name in structure:
            payload[name] = structure[name]
    if "sections" in structure:
        payload["sections"] = [
            {
                "id": section.get("id"),
                "translations": _i18n_rows(section["i18n"]),
                "items": [
                    {
                        "id": item.get("id"),
                        "kind": item["kind"],
                        "content_type": item["content_type"],
                        "object_id": item["object_id"],
                        "url": item["url"],
                        "is_published": True,
                        "translations": _i18n_rows(item["i18n"]),
                    }
                    for item in section["items"]
                ],
            }
            for section in structure["sections"]
        ]
    if getattr(obj, "live_entries", None) is not None:
        payload["entries"] = [
            {
                "id": None,
                "tool": entry["tool_id"],
                "translations": _i18n_rows(entry["translations"]),
            }
            for entry in obj.live_entries
        ]
    return payload


def _i18n_rows(texts: dict) -> list[dict]:
    return [{"language_code": language, **text} for language, text in sorted(texts.items())]


def editorial_fingerprint(obj) -> str:
    """SHA-256 of :func:`build_editorial_payload`."""
    return fingerprint_review_payload(build_editorial_payload(obj))
