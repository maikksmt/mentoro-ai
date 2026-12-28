"""
How the published pages are connected, read from what is already online.

Nobody maintains these connections twice: a guide that links to a use case, or
a use case that lists a tool, is the only place where that is written down. The
opposite direction and every suggestion follow from it. Everything comes from
the published snapshots (``live_i18n``, ``live_structure``), so neither a draft
nor a hidden page can change what visitors see.

A suggestion needs a reason a reader can check. One page links to the other, or
both share something that sets them apart from the rest. What most pages have in
common says nothing, and where there is no reason nothing is suggested.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Iterable, Iterator
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from django.contrib.postgres.fields import ArrayField
from django.db.models import Func, JSONField, TextField, Value
from django.db.models.fields.json import KeyTextTransform, KeyTransform
from django.db.models.functions import Cast, Concat

from catalog.models import Tool
from core.live_structure import live_relation_ids, live_relation_sets
from guides.models import Guide
from prompts.models import Prompt
from usecases.models import UseCase

MODELS = {"guide": Guide, "usecase": UseCase, "prompt": Prompt}
KINDS = {model: kind for kind, model in MODELS.items()}

#: First part of an address -> what it leads to.
_AREAS = {"guides": "guide", "usecases": "usecase", "prompts": "prompt", "catalog": "tool", "glossary": "term"}

#: What more than this share of all pages have in common is an everyday
#: feature: the assistant every page mentions, the term every page explains.
EVERYDAY_SHARE = 0.15
#: A few pages are no majority, however small the website is.
EVERYDAY_MINIMUM = 5
#: The same among pages of one kind, which are fewer and closer to each other.
EVERYDAY_SHARE_OF_KIND = 0.25
EVERYDAY_MINIMUM_OF_KIND = 3
#: A page that links to more than this share of all pages is a directory.
HUB_SHARE = 0.25
HUB_MINIMUM = 5
#: Two pages that merely mention the same thing need this many of them.
MIN_SHARED_MENTIONS = 2


class _Links(Func):
    """The addresses of our own pages in a text, as ``area/slug``."""

    template = "ARRAY(SELECT DISTINCT array_to_string(m, '/') FROM regexp_matches(%(expressions)s, 'g') AS m)"
    output_field = ArrayField(TextField())


class _LinkedItems(Func):
    """The cards of a guide's sections, without their texts' surroundings."""

    template = "jsonb_path_query_array(%(expressions)s, '$.sections[*].items[*]')"
    output_field = JSONField()


@dataclass(frozen=True)
class Page:
    """One published page in one language."""

    kind: str
    pk: int
    published_at: datetime | None
    #: Assigned by the author: ``("tool", pk)``, ``("category", pk)``, ``("tag", name)``.
    assigned: frozenset = frozenset()
    #: Linked in the text: ``("guide", pk)``, ``("tool", pk)``, ``("term", slug)`` and so on.
    linked: frozenset = frozenset()
    #: Shown as a card in the page itself.
    cards: frozenset = frozenset()

    @property
    def key(self) -> tuple[str, int]:
        return self.kind, self.pk

    @property
    def targets(self) -> frozenset:
        return self.linked | self.cards

    @property
    def features(self) -> frozenset:
        """What the page is about: everything assigned, and the tools and
        terms its text leads to."""
        return self.assigned | {target for target in self.targets if target[0] in ("tool", "term")}


@dataclass
class Connections:
    """All published guides, use cases and prompts in one language."""

    language_code: str
    pages: dict[tuple[str, int], Page] = field(default_factory=dict)

    @classmethod
    def load(cls, language_code: str) -> Connections:
        """One query per kind and one for the tools, whatever their number."""
        rows = {kind: list(_rows(model, language_code)) for kind, model in MODELS.items()}
        addresses = {("tool", slug): pk for pk, slug in Tool.objects.public().order_by().values_list("pk", "slug")}
        for kind, found in rows.items():
            for row in found:
                addresses.update({(kind, row[name]): row["pk"] for name in ("slug", "public_slug") if row[name]})

        def resolved(links) -> Iterator[tuple]:
            for link in links:
                area, _sep, slug = link.partition("/")
                kind = _AREAS[area]
                if kind == "term":
                    yield kind, slug
                elif (kind, slug) in addresses:
                    yield kind, addresses[kind, slug]

        connections = cls(language_code)
        for kind, model in MODELS.items():
            assigned = _assigned(model, language_code)
            for row in rows[kind]:
                key = kind, row["pk"]
                connections.pages[key] = Page(
                    kind, row["pk"], row["published_at"],
                    assigned=frozenset(assigned.get(row["pk"], ())),
                    linked=frozenset(resolved(row["links"])) - {key},
                    cards=frozenset(
                        (item["kind"], item["object_id"]) for item in row["items"] or () if item.get("object_id")
                    ) - {key},
                )
        return connections

    def page(self, obj, kind: str) -> Page:
        """``obj`` as published. A page that is not online has no links yet."""
        found = self.pages.get((kind, obj.pk))
        if found is not None:
            return found
        assigned = {
            (_SIGNALS[name], value) for name in _relations(type(obj)) for value in live_relation_ids(obj, name)
        }
        return Page(kind, obj.pk, None, assigned=frozenset(assigned))

    def _is_hub(self, page: Page) -> bool:
        links = sum(target in self.pages for target in page.targets)
        return links > max(HUB_MINIMUM, len(self.pages) * HUB_SHARE)

    def _direct(self, page: Page, other: Page) -> int:
        """In how many directions one page links to the other. The link of a
        directory says no more than that the page exists."""
        return sum(
            source.key != target.key and target.key in source.targets and not self._is_hub(source)
            for source, target in ((page, other), (other, page))
        )

    @staticmethod
    def _everyday(pages: Collection[Page], minimum: int, share: float) -> set:
        """What too many of the pages have in common to set two of them apart."""
        uses = Counter(feature for page in pages for feature in page.features)
        most = max(minimum, len(pages) * share)
        return {feature for feature, count in uses.items() if count > most}

    def similar(self, page: Page, limit: int) -> list[int]:
        """Pages of the same kind, the closest first."""
        others = [other for other in self.pages.values() if other.kind == page.kind and other.key != page.key]
        everyday = self._everyday(self.pages.values(), EVERYDAY_MINIMUM, EVERYDAY_SHARE) | self._everyday(
            (page, *others), EVERYDAY_MINIMUM_OF_KIND, EVERYDAY_SHARE_OF_KIND
        )
        ranked = []
        for other in others:
            if other.key in page.cards:
                continue
            direct = self._direct(page, other)
            assigned = len((page.assigned & other.assigned) - everyday)
            mentioned = len((page.features & other.features) - everyday) - assigned
            if direct or assigned or mentioned >= MIN_SHARED_MENTIONS:
                ranked.append(((direct, 2 * assigned + mentioned, *_recency(other)), other.pk))
        return [pk for _rank, pk in sorted(ranked, reverse=True)[:limit]]

    def across_kinds(self, page: Page, limit: int) -> list[tuple[str, int]]:
        """Pages of the other kinds that link here or are linked here."""
        ranked = []
        for other in self.pages.values():
            if other.kind == page.kind or other.key in page.cards:
                continue
            if direct := self._direct(page, other):
                # What links here is news to somebody who has read the text.
                ranked.append(((direct, page.key in other.targets, *_recency(other)), other.key))
        return [key for _rank, key in sorted(ranked, reverse=True)[:limit]]

    def leading_to(self, target: tuple, kinds: Iterable[str], limit: int) -> list[tuple[str, int]]:
        """Pages that deal with a tool or explain a term, the most specific
        first: assigned before merely linked, few such targets before many."""
        ranked = []
        for page in self.pages.values():
            if page.kind not in kinds or target not in page.assigned | page.targets:
                continue
            assigned = target in page.assigned
            if not assigned and self._is_hub(page):
                continue
            same_sort = sum(other[0] == target[0] for other in page.assigned | page.targets)
            ranked.append(((assigned, -same_sort, *_recency(page)), page.key))
        return [key for _rank, key in sorted(ranked, reverse=True)[:limit]]

    def objects(self, keys: list[tuple[str, int]]) -> list[tuple[Any, str]]:
        """``(object, kind)`` in the given order."""
        found = {
            kind: MODELS[kind].objects.visible_in_language(self.language_code).in_bulk(
                [pk for other, pk in keys if other == kind]
            )
            for kind in {kind for kind, _pk in keys}
        }
        return [(found[kind][pk], kind) for kind, pk in keys if pk in found[kind]]


#: Relation of a model -> kind of the feature it assigns.
_SIGNALS = {"tools": "tool", "categories": "category", "tags": "tag"}


def _relations(model) -> list[str]:
    return [name for name in _SIGNALS if hasattr(model, name)]


def _recency(page: Page) -> tuple:
    return page.published_at is not None, page.published_at.timestamp() if page.published_at else 0, page.pk


def _rows(model, language_code: str):
    text = KeyTransform(language_code, "live_i18n")
    pattern = rf"/{language_code}/({'|'.join(_AREAS)})/([\w-]+)/"
    return (
        model.objects.visible_in_language(language_code).order_by()
        .annotate(
            slug=KeyTextTransform("slug", text),
            public_slug=KeyTextTransform("public_slug", text),
            links=_Links(
                # The structure holds the sections' texts in every language;
                # the address says which of them a link belongs to.
                Concat(
                    Cast(text, TextField()), Value(" "), Cast("live_structure", TextField()),
                    output_field=TextField(),
                ),
                Value(pattern),
            ),
            items=_LinkedItems("live_structure"),
        )
        .values("pk", "published_at", "slug", "public_slug", "links", "items")
    )


def _assigned(model, language_code: str) -> dict[int, set]:
    visible = model.objects.visible_in_language(language_code)
    assigned: dict[int, set] = {}
    for name in _relations(model):
        for pk, values in live_relation_sets(visible, name).items():
            assigned.setdefault(pk, set()).update((_SIGNALS[name], value) for value in values)
    return assigned
