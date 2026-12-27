"""
Count and export what the retired comparisons left in the database.

Read-only. Without options it prints the inventory. ``--output`` also writes
everything to a JSON file: texts in all languages, entries, published
snapshots, stored versions, the images they embed with their checksums, the
former addresses, who has rights, and the content that still links to a
comparison. ``--compare`` checks the database against such a file.

It uses only what the release before the retirement has, too, so that this file
can be run there: docs/RELEASE_PROMPT_STUDIO.md shows how.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from urllib.parse import unquote

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.contenttypes.models import ContentType
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand, CommandError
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
            "pk": version.pk,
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


def _files(comparisons) -> dict[str, str | None]:
    """Checksum of each embedded image of our own, ``None`` if the file is missing."""
    found = {}
    for address in sorted({image for data in comparisons for image in data["images"]}):
        if not address.startswith(settings.MEDIA_URL):
            continue
        name = unquote(address.removeprefix(settings.MEDIA_URL).split("?")[0])
        found[address] = None
        if default_storage.exists(name):
            with default_storage.open(name) as file:
                found[address] = hashlib.sha256(file.read()).hexdigest()
    return found


def _addresses(comparisons) -> list[str]:
    """Where visitors found comparisons."""
    found = {f"/{code}{_ADDRESS}" for code, _name in settings.LANGUAGES}
    for data in comparisons:
        for code, live in (data["live_i18n"] or {}).items():
            slug = live.get("public_slug") or live.get("slug")
            if slug:
                found.add(f"/{code}{_ADDRESS}{slug}/")
    return sorted(found)


def _rights() -> dict[str, list[str]]:
    """Rights for comparisons per group, and those given to single accounts."""
    own = {"content_type__app_label": "compare"}
    found = {
        f"group {group.name}": sorted(group.permissions.filter(**own).values_list("codename", flat=True))
        for group in Group.objects.order_by("name")
    }
    for user in get_user_model().objects.filter(user_permissions__content_type__app_label="compare").distinct().order_by("pk"):
        found[f"account {user.pk}"] = sorted(user.user_permissions.filter(**own).values_list("codename", flat=True))
    return found


#: What a release must not change. Links and rights may.
_KEPT = ("comparisons", "versions", "files")


def _differences(before: dict, now: dict) -> list[str]:
    found = []
    for part in _KEPT:
        if part not in before:
            raise CommandError(f"The file has no part '{part}'. Was it written by this command?")
        if part == "files":
            old, new = before[part], now[part]
        else:
            key = "id" if part == "comparisons" else "pk"
            old, new = ({row[key]: row for row in data[part]} for data in (before, now))
        found += [f"{part}: {name} is missing" for name in old if name not in new]
        found += [f"{part}: {name} is new" for name in new if name not in old]
        found += [f"{part}: {name} has changed" for name in old if name in new and old[name] != new[name]]
    return found


class Command(BaseCommand):
    help = "Counts, exports and compares the retired comparisons. Read-only."

    def add_arguments(self, parser):
        parser.add_argument("--output", type=Path, help="write the complete export to this JSON file")

        parser.add_argument("--compare", type=Path, help="fail if something differs from this earlier export")

    def handle(self, *, output=None, compare=None, **options):
        before = json.loads(compare.read_text("utf-8")) if compare else None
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
        files, rights = _files(comparisons), _rights()
        for address in (address for address, checksum in files.items() if checksum is None):
            self.stdout.write(f"        image without a file: {address}")
        for name, codenames in rights.items():
            self.stdout.write(f"        rights of {name}: {', '.join(codenames) or 'none'}")
        # Through JSON, so that both sides of a comparison have the same types.
        data = json.loads(json.dumps({
            "counts": counts, "comparisons": comparisons, "versions": versions, "links": links, "files": files,
            "addresses": _addresses(comparisons), "rights": rights,
        }, cls=DjangoJSONEncoder))
        if output:
            output.write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf-8")
            self.stdout.write(f"Written to {output}")
        if before is not None:
            differences = _differences(before, data)
            if differences:
                raise CommandError("Not the same as before:\n" + "\n".join(differences))
            self.stdout.write("Unchanged: every comparison, version and image is the same as in the file.")
