"""Catalogue and glossary entries as labelled blocks, for their version history.
The editorial counterpart is :mod:`studio.documents`."""
from __future__ import annotations

from collections.abc import Iterator

from django.utils.translation import gettext as _

from catalog.models import AffiliateProgram, Category, Tool
from glossary.explanation import with_paragraphs
from studio.documents import Block
from studio.forms.reference import (
    AffiliateForm,
    CategoryForm,
    GlossaryForm,
    ToolForm,
    ToolTextForm,
)


def build_reference_document(model, payload: dict, language: str) -> list[Block]:
    return list(_BUILDERS[model.__name__](payload, language))


def _text(rows: list[dict], language: str) -> dict:
    return next((row for row in rows if row["language_code"] == language), {})


def _block(key, label, value, group="", kind="text") -> Iterator[Block]:
    if value not in (None, "", []):
        yield Block(key, str(label), kind, value if kind in {"list", "html"} else str(value), group)


def _yes(value) -> str:
    return _("yes") if value else _("no")


def _tool(payload, language):
    text, names = _text(payload["translations"], language), ToolTextForm.Meta.labels
    yield from _block("name", names["name"], text.get("name"), kind="title")
    for name in ("short_description", "long_description"):
        yield from _block(name, names[name], text.get(name), kind="html")
    for number, tier in enumerate(payload["pricing"], start=1):
        plan = _text(tier["translations"], language)
        group, key = _("Plan %(number)s") % {"number": number}, f"plan:{tier['id']}"
        yield from _block(f"{key}:name", _("Name"), plan.get("name") or _("not translated yet"), group)
        yield from _block(f"{key}:month", _("Price per month"), plan.get("price_month"), group)
        yield from _block(f"{key}:year", _("Price per year"), plan.get("price_year"), group)
        yield from _block(f"{key}:features", _("Features"), plan.get("features"), group, "list")
    labels, kinds = AffiliateForm.Meta.labels, dict(AffiliateProgram.COMMISSION_CHOICES)
    for number, program in enumerate(payload["affiliates"], start=1):
        group = _("Affiliate programme %(number)s") % {"number": number}
        for name, label in labels.items():
            value = kinds.get(program[name], program[name]) if name == "commission_type" else program[name]
            yield from _block(f"affiliate:{program['id']}:{name}", label, value, group)
    labels = ToolForm.Meta.labels
    for name in ("slug", "vendor", "website", "logo", "rating"):
        yield from _block(name, labels[name], payload[name])
    pricing = dict(Tool._meta.get_field("pricing_model").choices)
    yield from _block("pricing_model", labels["pricing_model"], pricing.get(payload["pricing_model"], payload["pricing_model"]))
    states = dict(Tool._meta.get_field("prompt_input").choices)
    yield from _block("prompt_input", labels["prompt_input"], states.get(payload.get("prompt_input"), ""))
    for name in ("free_tier", "is_featured"):
        yield from _block(name, labels[name], _yes(payload[name]))
    yield from _block("languages", _("Supported languages"), payload["language_support"], kind="list")
    rows = Category.objects.filter(pk__in=payload["categories"]).prefetch_related("translations")
    found = {row.pk: str(row) for row in rows}
    yield Block("categories", str(labels["categories"]), "list",
                sorted(found.get(pk, _("deleted category")) for pk in payload["categories"]))
    yield Block("tags", str(labels["tags"]), "list", payload["tags"])


def _category(payload, language):
    text = _text(payload["translations"], language)
    for name, label in CategoryForm.Meta.labels.items():
        yield from _block(name, label, text.get(name), kind="title" if name == "name" else "text")


def _glossary(payload, language):
    kinds = {"term": "title", "long_definition": "html"}
    for name, label in GlossaryForm.Meta.labels.items():
        value = payload[name]
        if name == "long_definition":
            # Older versions have sentences without a paragraph. With one, only
            # what somebody changed differs from a version out of the editor.
            value = with_paragraphs(value)
        yield from _block(name, label, value, kind=kinds.get(name, "text"))


_BUILDERS = {"Tool": _tool, "Category": _category, "GlossaryTerm": _glossary}
