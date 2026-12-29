"""
Version history of catalogue and glossary: tools with their pricing plans and
affiliate programmes, categories, glossary terms.

These entries have no draft, no review and no author. What is saved is public,
so restoring a version changes the website at once - unlike restoring editorial
content (:mod:`core.editorial_revisions`), which only produces a draft.

Never restored, because it is not part of the entry's content:

* when a tool becomes visible (``published_at``);
* which glossary terms are linked as translations of each other. Every language
  is an entry with a history of its own.
"""
from __future__ import annotations

import json
from hashlib import sha256

import reversion
from django.core.serializers.json import DjangoJSONEncoder
from django.db import transaction
from reversion.models import Version
from taggit.models import Tag, TaggedItem

from catalog.models import AffiliateProgram, Category, PricingTier, Tool
from core.editorial_content import ContentConflict
from core.editorial_payload import translated_field_names
from core.editorial_revisions import (
    apply_translations,
    child_rows,
    rows_by_model,
    translation_rows,
)
from glossary.models import GlossaryTerm

FIELDS = {
    Tool: (
        "slug", "vendor", "website", "logo", "language_support", "pricing_model",
        "free_tier", "prompt_input", "rating", "is_featured",
    ),
    Category: (),
    GlossaryTerm: ("term", "slug", "category", "short_definition", "long_definition"),
}
#: Added later: versions from before do not say anything about them.
LATER_FIELDS = {"prompt_input": ""}
AFFILIATE_FIELDS = (
    "network", "program_url", "commission_type", "commission_value", "cookie_days", "tracking_note",
)


def current_payload(obj) -> dict:
    """The stored content of ``obj``, read from the database."""
    model = type(obj)
    payload = dict(model.objects.filter(pk=obj.pk).values(*FIELDS[model]).get()) if FIELDS[model] else {}
    if hasattr(model, "_parler_meta"):
        payload["translations"] = _current_translations(obj)
    if model is Tool:
        payload["categories"] = sorted(obj.categories.values_list("pk", flat=True))
        payload["tags"] = sorted(obj.tags.names())
        payload["pricing"] = [
            {"id": tier.pk, "translations": _current_translations(tier)}
            for tier in PricingTier.objects.filter(tool=obj).order_by("pk")
        ]
        payload["affiliates"] = list(
            AffiliateProgram.objects.filter(tool=obj).order_by("pk").values("id", *AFFILIATE_FIELDS)
        )
    return payload


def _current_translations(obj) -> list[dict]:
    return list(
        obj.translations.order_by("language_code").values("language_code", *translated_field_names(type(obj)))
    )


def stored_payload(version) -> dict:
    """The same shape from a revision."""
    model = version.content_type.model_class()
    root, rows = version.field_dict, rows_by_model(version.revision)
    pk = root[model._meta.pk.attname]
    recorded = _recorded_fields(version)
    payload = {
        name: root[name] for name in FIELDS[model] if name not in LATER_FIELDS or name in recorded
    }
    if "logo" in payload:
        payload["logo"] = str(payload["logo"] or "")
    if hasattr(model, "_parler_meta"):
        payload["translations"] = translation_rows(rows, model, pk)
    if model is Tool:
        names = {row["id"]: row["name"] for row in rows.get(Tag, ())}
        names.update(Tag.objects.filter(pk__in=names).values_list("pk", "name"))
        payload["categories"] = sorted(int(value) for value in root["categories"])
        payload["tags"] = sorted(
            names[row["tag_id"]] for row in rows.get(TaggedItem, ())
            if row["content_type_id"] == version.content_type_id and row["object_id"] == pk and row["tag_id"] in names
        )
        payload["pricing"] = [
            {"id": row["id"], "translations": translation_rows(rows, PricingTier, row["id"])}
            for row in child_rows(rows, PricingTier, "tool_id", pk, "id")
        ]
        payload["affiliates"] = [
            {name: row[name] for name in ("id", *AFFILIATE_FIELDS)}
            for row in child_rows(rows, AffiliateProgram, "tool_id", pk, "id")
        ]
    return payload


def _recorded_fields(version) -> set[str]:
    """``field_dict`` fills in the default of a column that did not exist yet,
    which would look like a decision somebody made."""
    return set(json.loads(version.serialized_data)[0]["fields"])


def content_token(obj) -> str:
    """Changes whenever anything a person can edit changes."""
    data = json.dumps(current_payload(obj), cls=DjangoJSONEncoder, sort_keys=True)
    return sha256(data.encode()).hexdigest()


def keep_in_history(obj, *, actor, comment: str) -> None:
    """Record the current state if no revision has it yet: entries from before
    the Studio, or changed by a script. Otherwise the first edit would be the
    moment the previous text is lost."""
    newest = Version.objects.get_for_object(obj).first()
    if newest is not None:
        current = current_payload(obj)
        unset = {name: value for name, value in LATER_FIELDS.items() if name in current}
        if _same({**unset, **stored_payload(newest)}, current):
            return
    with reversion.create_revision(atomic=False):
        reversion.set_user(actor)
        reversion.set_comment(comment)
        reversion.add_to_revision(obj)


def _same(one: dict, other: dict) -> bool:
    return json.dumps(one, cls=DjangoJSONEncoder, sort_keys=True) == json.dumps(
        other, cls=DjangoJSONEncoder, sort_keys=True
    )


def restore(obj, version, *, actor, expected_token: str) -> bool:
    """Make ``version`` the current, public state. False if it already is."""
    model, payload = type(obj), stored_payload(version)
    with transaction.atomic():
        locked = model.objects.order_by().select_for_update().get(pk=obj.pk)
        if content_token(locked) != expected_token:
            raise ContentConflict
        current = current_payload(locked)
        # What the version does not know stays as it is.
        payload = {**{name: current[name] for name in LATER_FIELDS if name in current}, **payload}
        if _same(payload, current):
            return False
        keep_in_history(locked, actor=actor, comment="saved before restoring")
        with reversion.create_revision(atomic=False):
            reversion.set_user(actor)
            reversion.set_comment(f"restored version {version.pk}")
            _apply(locked, payload)
            reversion.add_to_revision(locked)
    return True


def _apply(obj, payload: dict) -> None:
    model = type(obj)
    for name in FIELDS[model]:
        if name == "slug" and _slug_is_taken(obj, payload["slug"]):
            continue
        if name == "logo" and payload["logo"] and not obj.logo.storage.exists(payload["logo"]):
            continue
        setattr(obj, name, payload[name])
    obj.save()
    if payload.get("translations"):
        apply_translations(obj, payload["translations"])
    if model is Tool:
        obj.categories.set(Category.objects.filter(pk__in=payload["categories"]))
        obj.tags.set(Tag.objects.filter(name__in=payload["tags"]))
        _apply_children(obj, PricingTier, payload["pricing"])
        _apply_children(obj, AffiliateProgram, payload["affiliates"])


def _slug_is_taken(obj, slug: str) -> bool:
    others = type(obj).objects.filter(slug=slug).exclude(pk=obj.pk)
    if isinstance(obj, GlossaryTerm):
        others = others.filter(language=obj.language)
    return others.exists()


def _apply_children(tool, model, rows: list[dict]) -> None:
    existing = {child.pk: child for child in model.objects.filter(tool=tool)}
    for pk in existing.keys() - {row["id"] for row in rows}:
        existing[pk].delete()
    for row in rows:
        child = existing.get(row["id"]) or model(tool=tool)
        for name, value in row.items():
            if name not in {"id", "translations"}:
                setattr(child, name, value)
        child.save()
        if "translations" in row:
            apply_translations(child, row["translations"])
