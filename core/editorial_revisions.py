"""
Version history of editorial content: list, read, restore, recover.

A stored revision is turned into the same payload shape the current content has
(:func:`core.editorial_payload.build_editorial_payload`), so reading, comparing
and restoring all work on one structure.

Restoring brings back *content* and nothing else. Status, author, review
binding, the published version and the publication date are never taken from an
old revision: a restored version is an ordinary edit and goes through review
like any other. Only rows that belong to the object itself are read from a
revision, because one revision may contain several objects.
"""
from __future__ import annotations

from collections import defaultdict

import reversion
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils.text import slugify
from reversion.models import Version

from catalog.models import Category, Tool
from core.authz import EditorialActor
from core.editorial_content import editing
from core.editorial_payload import SCHEMA, translated_field_names


def history(obj):
    """All root versions, newest first."""
    return Version.objects.get_for_object(obj).select_related("revision__user")


def payload_from_version(version) -> dict:
    """The content of ``version``'s object at that point in time.

    ``sections``/``entries`` are missing (not empty) when the revision holds
    no such rows: very old revisions did not record them at all.
    """
    model = version.content_type.model_class()
    root = version.field_dict
    rows = _rows_by_model(version.revision)
    root_pk = root[model._meta.pk.attname]
    payload = {
        "schema": SCHEMA,
        "type": model._meta.label_lower,
        "translations": _translation_rows(rows, model, root_pk),
    }
    for name in ("is_starter", "tools", "categories"):
        if name in root:
            value = root[name]
            payload[name] = sorted(int(pk) for pk in value) if isinstance(value, list) else value
    if hasattr(model, "sections"):
        section_model = model._meta.get_field("sections").related_model
        item_model = section_model._meta.get_field("items").related_model
        sections = _children(rows, section_model, "guide_id", root_pk, "order")
        if sections:
            payload["sections"] = [
                {
                    "id": section["id"],
                    "translations": _translation_rows(rows, section_model, section["id"]),
                    "items": [
                        {
                            "id": item["id"],
                            "kind": item["kind"],
                            "content_type": item["content_type_id"],
                            "object_id": item["object_id"],
                            "url": item["url"],
                            "is_published": item["is_published"],
                            "translations": _translation_rows(rows, item_model, item["id"]),
                        }
                        for item in _children(rows, item_model, "section_id", section["id"], "order")
                    ],
                }
                for section in sections
            ]
    if hasattr(model, "tool_entries"):
        payload.pop("tools", None)
        entry_model = model._meta.get_field("tool_entries").related_model
        entries = _children(rows, entry_model, "comparison_id", root_pk, "position")
        if entries:
            payload["entries"] = [
                {
                    "id": entry["id"],
                    "tool": entry["tool_id"],
                    "translations": _translation_rows(rows, entry_model, entry["id"]),
                }
                for entry in entries
            ]
    return payload


def _rows_by_model(revision) -> dict:
    rows = defaultdict(list)
    for version in revision.version_set.select_related("content_type"):
        rows[version.content_type.model_class()].append(version.field_dict)
    return rows


def _children(rows, model, parent_field, parent_pk, order_field) -> list[dict]:
    return sorted(
        (row for row in rows.get(model, ()) if row[parent_field] == parent_pk),
        key=lambda row: (row[order_field], row["id"]),
    )


def _translation_rows(rows, model, master_pk) -> list[dict]:
    fields = translated_field_names(model)
    return sorted(
        (
            {"language_code": row["language_code"], **{name: row[name] for name in fields}}
            for row in rows.get(model._parler_meta.root_model, ())
            if row["master_id"] == master_pk
        ),
        key=lambda row: row["language_code"],
    )


# ---------------------------------------------------------------------------
# Writing a payload back
# ---------------------------------------------------------------------------


def restore_version(obj, version, *, actor, expected_token: str | None):
    """Make ``version``'s content the current draft. Returns the edit session."""
    payload = payload_from_version(version)
    comment = f"restored version {version.pk}"
    with editing(obj, actor=actor, comment=comment, expected_token=expected_token) as session:
        _apply_payload(session.obj, payload)
    return session


def _apply_payload(obj, payload: dict) -> None:
    """Languages, sections and entries the payload does not mention keep their
    current state; see :func:`payload_from_version`."""
    _apply_translations(obj, payload["translations"])
    if "is_starter" in payload:
        obj.is_starter = payload["is_starter"]
    if "tools" in payload:
        obj.tools.set(Tool.objects.filter(pk__in=payload["tools"]))
    if "categories" in payload:
        obj.categories.set(Category.objects.filter(pk__in=payload["categories"]))
    if "sections" in payload:
        _apply_sections(obj, payload["sections"])
    if "entries" in payload:
        _apply_entries(obj, payload["entries"])
    obj.save()


def _apply_translations(obj, rows: list[dict]) -> None:
    model = obj._parler_meta.root_model
    for row in rows:
        values = {name: value for name, value in row.items() if name != "language_code"}
        translation = model.objects.filter(
            master_id=obj.pk, language_code=row["language_code"]
        ).first()
        if translation is None:
            translation = model(master_id=obj.pk, language_code=row["language_code"])
        if "slug" in values:
            values["slug"] = _free_slug(model, values["slug"], translation)
        for name, value in values.items():
            setattr(translation, name, value)
        translation.save()
    obj._translations_cache.clear()


def _free_slug(model, wanted: str, translation) -> str:
    """``wanted`` unless something else took it in the meantime."""
    taken = model.objects.exclude(pk=translation.pk)
    slug, number = wanted, 2
    while taken.filter(slug=slug).exists():
        slug = f"{wanted[:210]}-{number}"
        number += 1
    return slug or slugify(getattr(translation, "title", "")) or "restored"


def _apply_sections(guide, sections: list[dict]) -> None:
    model = guide.sections.model
    existing = {section.pk: section for section in guide.sections.all()}
    kept = [entry["id"] for entry in sections if entry["id"] in existing]
    guide.sections.exclude(pk__in=kept).delete()
    # (guide, order) is unique, so free the target range first.
    free_positions(guide.sections, "order", len(sections))
    for order, entry in enumerate(sections):
        section = existing.get(entry["id"]) or model(guide=guide)
        section.order = order
        section.save()
        _apply_translations(section, entry["translations"])
        _apply_items(section, entry["items"])


def _apply_items(section, items: list[dict]) -> None:
    model = section.items.model
    existing = {item.pk: item for item in section.items.all()}
    section.items.exclude(pk__in=[entry["id"] for entry in items]).delete()
    for order, entry in enumerate(items):
        item = existing.get(entry["id"]) or model(section=section)
        item.order = order
        item.kind = entry["kind"]
        item.content_type_id = entry["content_type"]
        item.object_id = entry["object_id"]
        item.url = entry["url"]
        item.is_published = entry["is_published"]
        item.save()
        _apply_translations(item, entry["translations"])


def _apply_entries(comparison, entries: list[dict]) -> None:
    model = comparison.tool_entries.model
    available = set(
        Tool.objects.filter(pk__in=[entry["tool"] for entry in entries]).values_list("pk", flat=True)
    )
    entries = [entry for entry in entries if entry["tool"] in available]
    existing = {entry.tool_id: entry for entry in comparison.tool_entries.all()}
    comparison.tool_entries.exclude(tool_id__in=available).delete()
    for position, data in enumerate(entries):
        entry = existing.get(data["tool"]) or model(comparison=comparison, tool_id=data["tool"])
        entry.position = position
        entry.save()
        _apply_translations(entry, data["translations"])


def free_positions(queryset, field: str, count: int) -> None:
    """Move every row out of ``0..count`` without two ever colliding."""
    start = max([count, *queryset.values_list(field, flat=True)]) + 1
    for offset, pk in enumerate(queryset.order_by("pk").values_list("pk", flat=True)):
        queryset.filter(pk=pk).update(**{field: start + offset})


# ---------------------------------------------------------------------------
# Deleted content
# ---------------------------------------------------------------------------


def deleted_versions(model, actor: EditorialActor) -> list[Version]:
    """Last version of each deleted object the actor may recover. Ownership
    comes from the stored data; there is no row left to ask."""
    versions = Version.objects.get_deleted(model).select_related("revision__user")
    return [version for version in versions if _may_recover(actor, version)]


def _may_recover(actor: EditorialActor, version) -> bool:
    if actor.is_admin:
        return True
    return actor.has_role and version.field_dict.get("author_id") == actor.user.pk


def recover_deleted(version, *, actor):
    """
    Bring deleted content back as a draft under its original author and id.
    It is never public again by itself, whatever it was before.
    """
    model = version.content_type.model_class()
    if not _may_recover(EditorialActor(actor), version):
        raise PermissionDenied
    stored = version.field_dict
    pk = stored[model._meta.pk.attname]
    author_model = model._meta.get_field("author").related_model
    payload = payload_from_version(version)
    with transaction.atomic(), reversion.create_revision(atomic=False):
        reversion.set_user(actor)
        reversion.set_comment(f"recovered version {version.pk}")
        if model._default_manager.select_for_update().filter(pk=pk).exists():
            return model._default_manager.get(pk=pk)
        author_id = stored.get("author_id")
        obj = model(
            pk=pk,
            author_id=author_id if author_model.objects.filter(pk=author_id).exists() else None,
            created_at=stored["created_at"],
        )
        obj.save(force_insert=True)
        _apply_payload(obj, payload)
        reversion.add_to_revision(obj)
    return obj


def version_for(obj, version_id: int) -> Version | None:
    """A version by id, only if it really belongs to ``obj``."""
    return (
        Version.objects.get_for_object(obj)
        .filter(pk=version_id)
        .select_related("revision__user")
        .first()
    )


def deleted_version_for(model, version_id: int) -> Version | None:
    content_type = ContentType.objects.get_for_model(model)
    version = Version.objects.filter(pk=version_id, content_type=content_type).first()
    if version is None or model._default_manager.filter(pk=version.object_id).exists():
        return None
    return version
