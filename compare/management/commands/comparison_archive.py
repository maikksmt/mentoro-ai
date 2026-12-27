"""
Count and export what the retired comparisons left in the database.

Read-only. Without ``--output`` it prints the inventory; with it, everything is
also written to a JSON file: texts in all languages, entries, published
snapshots, stored versions, the images they embed, and the guides that still
link to a comparison. See ``docs/COMPARISONS_RETIREMENT.md``.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from django.contrib.contenttypes.models import ContentType
from django.core.management.base import BaseCommand
from django.core.serializers.json import DjangoJSONEncoder
from django.db.models import Q
from reversion.models import Version

from catalog.models import Tool
from compare.models import Comparison, ComparisonToolEntry
from glossary.models import GlossaryTerm
from guides.models import Guide, GuideItem, GuideSection
from prompts.models import Prompt
from usecases.models import UseCase

_IMAGE = re.compile(r"""<img\b[^>]*?\bsrc=["']([^"']+)""", re.IGNORECASE)
_ADDRESS = "/compare/"


def _row(obj) -> dict:
    """Every stored column, unlike a serializer that knows only some."""
    return {field.attname: getattr(obj, field.attname) for field in obj._meta.concrete_fields}


def _translations(obj) -> list[dict]:
    rows = obj._parler_meta.root_model.objects.filter(master_id=obj.pk).order_by("language_code")
    return [_row(row) for row in rows]


def _comparison(obj) -> dict:
    data = _row(obj)
    data["translations"] = _translations(obj)
    data["entries"] = [
        {**_row(entry), "tool_slug": entry.tool.slug, "translations": _translations(entry)}
        for entry in obj.tool_entries.select_related("tool").order_by("position", "pk")
    ]
    data["images"] = sorted(set(_IMAGE.findall(json.dumps(data, cls=DjangoJSONEncoder).replace('\\"', '"'))))
    return data


def _versions() -> list[dict]:
    """Stored versions of comparisons and their entries, deleted ones included."""
    models = [Comparison, ComparisonToolEntry]
    models += [model._parler_meta.root_model for model in models]
    types = ContentType.objects.get_for_models(*models).values()
    rows = Version.objects.filter(content_type__in=types).select_related("revision", "content_type").order_by("pk")
    return [
        {
            "model": version.content_type.model,
            "object_id": version.object_id,
            "revision": version.revision_id,
            "date": version.revision.date_created,
            "comment": version.revision.comment,
            "data": version.serialized_data,
        }
        for version in rows
    ]


def _links() -> list[str]:
    """Content whose text or links still lead to a comparison."""
    found = []
    kind = ContentType.objects.get_for_model(Comparison)
    for item in GuideItem.objects.filter(
        Q(content_type=kind) | Q(kind="comparison") | Q(url__contains=_ADDRESS)
    ).select_related("section").order_by("pk"):
        found.append(f"guide {item.section.guide_id}: link {item.pk}")
    for model in (Guide, GuideSection, Prompt, UseCase, Tool):
        rows = model._parler_meta.root_model
        for row in rows.objects.order_by("master_id", "language_code"):
            if any(_ADDRESS in str(value) for value in _row(row).values()):
                found.append(f"{model._meta.model_name} {row.master_id}: text ({row.language_code})")
    for term in GlossaryTerm.objects.order_by("pk"):
        if any(_ADDRESS in str(value) for value in _row(term).values()):
            found.append(f"glossary term {term.pk}: text ({term.language})")
    return found


class Command(BaseCommand):
    help = "Counts and exports the retired comparisons. Read-only."

    def add_arguments(self, parser):
        parser.add_argument("--output", type=Path, help="write the complete export to this JSON file")

    def handle(self, *, output, **options):
        comparisons = [_comparison(obj) for obj in Comparison._default_manager.order_by("pk")]
        versions, links = _versions(), _links()
        counts = {
            "comparisons": len(comparisons),
            "published snapshots": sum(bool(data["live_i18n"]) for data in comparisons),
            "translations": sum(len(data["translations"]) for data in comparisons),
            "entries": sum(len(data["entries"]) for data in comparisons),
            "entry translations": sum(
                len(entry["translations"]) for data in comparisons for entry in data["entries"]
            ),
            "stored versions": len(versions),
            "embedded images": len({image for data in comparisons for image in data["images"]}),
            "links from other content": len(links),
        }
        for name, count in counts.items():
            self.stdout.write(f"{count:>6}  {name}")
        for link in links:
            self.stdout.write(f"        {link}")
        if output:
            data = {"counts": counts, "comparisons": comparisons, "versions": versions, "links": links}
            output.write_text(json.dumps(data, cls=DjangoJSONEncoder, ensure_ascii=False, indent=2), "utf-8")
            self.stdout.write(f"Written to {output}")
