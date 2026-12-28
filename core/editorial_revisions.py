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

import json
from collections import defaultdict

import reversion
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils.text import slugify
from reversion.models import Version
from taggit.models import Tag, TaggedItem

from catalog.models import Category, Tool
from core.authz import EditorialActor
from core.editorial_content import editing, lock_content, return_to_draft
from core.editorial_payload import (
    SCHEMA,
    build_editorial_payload,
    payload_from_live,
    translated_field_names,
)
from core.retired import refuse_retired


def history(obj):
    """All root versions, newest first."""
    return Version.objects.get_for_object(obj).select_related("revision__user")


def payload_from_version(version) -> dict:
    """The content of ``version``'s object at that point in time.

    A part is missing when the revision did not record it, and empty when it
    recorded that there was none. Rows alone cannot tell the two apart, so the
    stored root row is asked which generation it comes from, see
    :func:`_recorded_parts`.
    """
    model = version.content_type.model_class()
    root = version.field_dict
    rows = rows_by_model(version.revision)
    recorded = _recorded_parts(version)
    root_pk = root[model._meta.pk.attname]
    payload = {
        "schema": SCHEMA,
        "type": model._meta.label_lower,
        "translations": translation_rows(rows, model, root_pk),
    }
    for name in ("is_starter", "tools", "categories"):
        if name in root:
            value = root[name]
            payload[name] = sorted(int(pk) for pk in value) if isinstance(value, list) else value
    if hasattr(model, "sections"):
        section_model = model._meta.get_field("sections").related_model
        item_model = section_model._meta.get_field("items").related_model
        sections = child_rows(rows, section_model, "guide_id", root_pk, "order")
        if sections or "sections" in recorded:
            payload["sections"] = [
                {
                    "id": section["id"],
                    "translations": translation_rows(rows, section_model, section["id"]),
                    "items": [
                        {
                            "id": item["id"],
                            "kind": item["kind"],
                            "content_type": item["content_type_id"],
                            "object_id": item["object_id"],
                            "url": item["url"],
                            "is_published": item["is_published"],
                            "translations": translation_rows(rows, item_model, item["id"]),
                        }
                        for item in child_rows(rows, item_model, "section_id", section["id"], "order")
                    ],
                }
                for section in sections
            ]
            if "sections" not in recorded:
                _drop_unrecorded(payload["sections"])
    if hasattr(model, "tool_entries"):
        payload.pop("tools", None)
        entry_model = model._meta.get_field("tool_entries").related_model
        entries = child_rows(rows, entry_model, "comparison_id", root_pk, "position")
        if entries or "entries" in recorded:
            payload["entries"] = [
                {
                    "id": entry["id"],
                    "tool": entry["tool_id"],
                    "translations": translation_rows(rows, entry_model, entry["id"]),
                }
                for entry in entries
            ]
            if "entries" not in recorded:
                _drop_unrecorded(payload["entries"])
    if hasattr(model, "tagged_items") and "tags" in recorded:
        root_type = version.content_type_id
        # A tag renamed since is still the same tag, a deleted one keeps the
        # name it had.
        tag_names = {row["id"]: row["name"] for row in rows.get(Tag, ())}
        tag_names.update(Tag.objects.filter(pk__in=tag_names).values_list("pk", "name"))
        payload["tags"] = sorted(
            tag_names[row["tag_id"]]
            for row in rows.get(TaggedItem, ())
            if row["content_type_id"] == root_type and row["object_id"] == root_pk and row["tag_id"] in tag_names
        )
    return payload


#: Part of the content -> root field that every revision has which recorded it.
#: ``review_payload_fingerprint`` came right after the complete child graph
#: (Beta 11.11), ``live_structure`` together with the Studio and the tags.
_GENERATION_MARKERS = {
    "sections": "review_payload_fingerprint",
    "entries": "review_payload_fingerprint",
    "tags": "live_structure",
}


def _recorded_parts(version) -> set[str]:
    """Parts whose absence from the revision means "there were none".

    Reads the raw stored fields: ``field_dict`` fills in defaults for columns
    that did not exist yet and would make every revision look recent. When in
    doubt a part counts as unrecorded, which keeps the current rows.
    """
    try:
        stored = json.loads(version.serialized_data)[0]["fields"]
    except (ValueError, LookupError, TypeError):
        return set()
    return {part for part, marker in _GENERATION_MARKERS.items() if marker in stored}


def _drop_unrecorded(children: list[dict]) -> None:
    """The oldest revisions hold bare section and entry rows without their
    texts and links. Nothing there means "unknown", not "none"."""
    for child in children:
        for name in ("translations", "items"):
            if not child.get(name):
                child.pop(name, None)


def unrecorded_parts(payload: dict, current: dict) -> list[str]:
    """Parts the content has now but the stored version knows nothing about."""
    missing = [name for name in ("sections", "entries", "tags") if name in current and name not in payload]
    children = [*payload.get("sections", ()), *payload.get("entries", ())]
    if any("translations" not in child for child in children):
        missing.append("child_texts")
    if any("items" not in section for section in payload.get("sections", ())):
        missing.append("items")
    return missing


def unavailable_references(payload: dict) -> dict[str, int]:
    """How many of the things a stored version refers to no longer exist."""
    missing = {
        "tools": _count_missing(
            Tool, {*payload.get("tools", ()), *(entry["tool"] for entry in payload.get("entries", ()))}
        ),
        "categories": _count_missing(Category, set(payload.get("categories", ()))),
        "tags": len(
            set(payload.get("tags", ()))
            - set(Tag.objects.filter(name__in=payload.get("tags", ())).values_list("name", flat=True))
        ),
        "links": 0,
    }
    targets = defaultdict(set)
    for section in payload.get("sections", ()):
        for item in section.get("items", ()):
            if not item["url"] and item["content_type"] and item["object_id"]:
                targets[item["content_type"]].add(item["object_id"])
    for content_type_id, pks in targets.items():
        content_type = ContentType.objects.filter(pk=content_type_id).first()
        model = content_type.model_class() if content_type else None
        missing["links"] += _count_missing(model, pks) if model else len(pks)
    return {name: count for name, count in missing.items() if count}


def _count_missing(model, pks: set) -> int:
    return len(pks) - model._default_manager.filter(pk__in=pks).count() if pks else 0


def rows_by_model(revision) -> dict:
    rows = defaultdict(list)
    for version in revision.version_set.select_related("content_type"):
        rows[version.content_type.model_class()].append(version.field_dict)
    return rows


def child_rows(rows, model, parent_field, parent_pk, order_field) -> list[dict]:
    return sorted(
        (row for row in rows.get(model, ()) if row[parent_field] == parent_pk),
        key=lambda row: (row[order_field], row["id"]),
    )


def translation_rows(rows, model, master_pk) -> list[dict]:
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
    """
    Make ``version``'s content the current draft, exactly: what was added later
    - a language, a section, a link, a compared tool, a tag - is gone from the
    draft again. Two things limit that:

    * parts the version never recorded keep their current state;
    * tools, categories and tags that were deleted since cannot come back.

    Nothing is lost: if the current draft is not in the history yet, it is
    written there first. The published version stays online unchanged, in every
    language. Returns the edit session.
    """
    payload = payload_from_version(version)
    comment = f"restored version {version.pk}"
    with transaction.atomic():
        _keep_current_in_history(obj, actor=actor)
        with editing(obj, actor=actor, comment=comment, expected_token=expected_token) as session:
            _apply_payload(session.obj, payload)
        if not session.changed:
            # Nothing was replaced, so there is nothing to keep either.
            transaction.set_rollback(True)
    return session


def _keep_current_in_history(obj, *, actor, comment="saved before restoring") -> None:
    """Content saved outside the Studio may be missing from the history."""
    locked = lock_content(obj._meta.concrete_model, obj.pk)
    current = build_editorial_payload(locked)
    newest = history(locked).first()
    if newest is not None:
        stored = payload_from_version(newest)
        if all(stored.get(name) == value for name, value in current.items()):
            return
    with reversion.create_revision(atomic=False):
        if actor is not None:
            reversion.set_user(actor)
        reversion.set_comment(comment)
        reversion.add_to_revision(locked)


def draft_differs_from_published(obj) -> bool:
    """Whether the current rows hold anything but the published content."""
    live, current = payload_from_live(obj), build_editorial_payload(obj)
    return any(_without_ids(current[name]) != _without_ids(value) for name, value in live.items())


def _without_ids(value):
    if isinstance(value, dict):
        return {name: _without_ids(part) for name, part in value.items() if name != "id"}
    return [_without_ids(part) for part in value] if isinstance(value, list) else value


def reset_draft_to_published(obj) -> None:
    """
    Put the published content back into the current rows.

    Only for rolling the application back to a release that shows current rows
    on public pages (``prepare_rollback``). The draft is in the history before
    it is replaced, and no longer in review or approved afterwards.
    """
    with transaction.atomic():
        locked = lock_content(obj._meta.concrete_model, obj.pk)
        _keep_current_in_history(locked, actor=None, comment="saved before rollback")
        with reversion.create_revision(atomic=False):
            reversion.set_comment("reset to the published version")
            _apply_payload(locked, payload_from_live(locked))
            return_to_draft(locked)
            reversion.add_to_revision(lock_content(type(locked), locked.pk))


def _apply_payload(obj, payload: dict) -> None:
    """Parts the payload does not mention keep their current state; see
    :func:`payload_from_version`."""
    if payload["translations"]:  # else a damaged revision
        apply_translations(obj, payload["translations"])
    if "is_starter" in payload:
        obj.is_starter = payload["is_starter"]
    if "tools" in payload:
        obj.tools.set(Tool.objects.filter(pk__in=payload["tools"]))
    if "categories" in payload:
        obj.categories.set(Category.objects.filter(pk__in=payload["categories"]))
    if "tags" in payload:
        obj.tags.set(Tag.objects.filter(name__in=payload["tags"]))
    if "sections" in payload:
        _apply_sections(obj, payload["sections"])
    if "entries" in payload:
        _apply_entries(obj, payload["entries"])
    obj.save()


def apply_translations(obj, rows: list[dict]) -> None:
    model = obj._parler_meta.root_model
    wanted = [row["language_code"] for row in rows]
    for surplus in model.objects.filter(master_id=obj.pk).exclude(language_code__in=wanted):
        surplus.delete()  # one by one, which is what clears Parler's cache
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
        if "translations" in entry:
            apply_translations(section, entry["translations"])
        if "items" in entry:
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
        apply_translations(item, entry["translations"])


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
        if "translations" in data:
            apply_translations(entry, data["translations"])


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
    refuse_retired(model)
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
