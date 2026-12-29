"""
Narrowing a finished search by type and topic.

Works on the complete answer of :func:`search.services.search_site`, so no
filter can hide a match that a limit had already cut off, and nothing is
offered that the published results do not carry themselves. Visibility was
decided by the adapters; nothing here asks the database for content.

A topic is a category or a tag, whichever the kind of content uses. They stand
in one list because one of them is chosen at a time: no result has both.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from urllib.parse import quote, urlencode

from catalog.models import CategoryTranslation
from glossary.names import sort_key
from search.responses import SearchKindCount, SearchResponse, build_counts
from search.result_types import SearchFacet, SearchResult, SearchResultKind, SearchTopic


@dataclass(frozen=True, slots=True)
class TopicOption:
    topic: SearchTopic
    #: Results of the chosen type with this topic.
    count: int


@dataclass(frozen=True, slots=True)
class NarrowedSearch:
    """What the page shows of one answer, and what else can be chosen."""

    query: str
    results: tuple[SearchResult, ...]
    kind: SearchResultKind | None
    topic: SearchTopic | None
    #: Asked for, but nothing in this answer belongs to it.
    topic_is_unknown: bool
    #: Per type, within the chosen topic: what a click on the type will show.
    counts: tuple[SearchKindCount, ...]
    categories: tuple[TopicOption, ...]
    tags: tuple[TopicOption, ...]

    @property
    def total_count(self) -> int:
        return sum(entry.count for entry in self.counts)

    @property
    def is_narrowed(self) -> bool:
        return self.kind is not None or self.topic is not None

    def _url(self, **filters) -> str:
        values = {"q": self.query, **filters}
        return "?" + urlencode({name: value for name, value in values.items() if value}, quote_via=quote, safe="")

    @property
    def kind_links(self) -> tuple[tuple[SearchResultKind, int, str], ...]:
        topic = self.topic and self.topic.value
        return tuple((entry.kind, entry.count, self._url(type=entry.kind, topic=topic)) for entry in self.counts if entry.count)

    @property
    def url_without_kind(self) -> str:
        return self._url(topic=self.topic and self.topic.value)

    @property
    def url_without_filters(self) -> str:
        return self._url()


def narrow(response: SearchResponse, *, kind: str | None = None, topic: str | None = None) -> NarrowedSearch:
    """
    ``response`` as the values of an address ask for it.

    A value that fits no result is left out rather than answered with an empty
    page: it comes from an old link or from the other language, not from a
    choice this page has offered.
    """
    chosen_kind = SearchResultKind(kind) if kind in SearchResultKind else None
    if chosen_kind and not response.count_for(chosen_kind):
        chosen_kind = None
    of_kind = tuple(result for result in response.results if chosen_kind in (None, result.kind))

    counts = Counter(found for result in of_kind for found in set(result.topics))
    chosen_topic = _requested(topic, counts, response.language_code) if topic else None
    results = response.results if chosen_topic is None else tuple(
        result for result in response.results if chosen_topic in result.topics
    )
    options = {
        facet: tuple(sorted(
            (TopicOption(found, count) for found, count in counts.items() if found.facet is facet),
            key=lambda option: sort_key(option.topic.name),
        ))
        for facet in SearchFacet
    }
    if chosen_topic is None and all(count == len(of_kind) for count in counts.values()):
        # Every topic covers all results, so choosing one would change nothing.
        options = dict.fromkeys(SearchFacet, ())
    return NarrowedSearch(
        query=response.query.value,
        results=tuple(result for result in results if chosen_kind in (None, result.kind)),
        kind=chosen_kind,
        topic=chosen_topic,
        topic_is_unknown=bool(topic) and chosen_topic is None,
        counts=build_counts(results),
        categories=options[SearchFacet.CATEGORY],
        tags=options[SearchFacet.TAG],
    )


def _requested(value: str, found: Counter[SearchTopic], language_code: str) -> SearchTopic | None:
    by_value = {topic.value: topic for topic in found}
    if value in by_value:
        return by_value[value]
    facet, _sep, key = value.partition("-")
    if facet != SearchFacet.CATEGORY or not found or not key or "\x00" in key:
        return None
    # Each language has its own address for a category. After switching the
    # language the choice stays, as in the catalogue.
    slugs = CategoryTranslation.objects.filter(
        language_code=language_code, master__translations__slug=key
    ).values_list("slug", flat=True)
    return next((by_value[name] for slug in slugs if (name := f"{facet}-{slug}") in by_value), None)
