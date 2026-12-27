"""
What one global search returns.

Pure data, immutable, template-friendly: no querysets, no model instances, no
request, no pagination metadata and no timing. A view decides how to present
this; it never has to reach past it.
"""
from __future__ import annotations

from dataclasses import dataclass

from search.glossary import GlossaryMatch
from search.query import NormalizedSearchQuery
from search.result_types import SearchResult, SearchResultKind

#: Stable order for the per-kind counts. Presentation order only - it has no
#: influence on how results themselves are sorted.
COUNT_ORDER: tuple[SearchResultKind, ...] = tuple(SearchResultKind)


@dataclass(frozen=True, slots=True)
class SearchKindCount:
    """How many results one content type contributed."""

    kind: SearchResultKind
    count: int

    def __post_init__(self) -> None:
        if self.count < 0:
            raise ValueError(f"count must not be negative, got {self.count!r}")


@dataclass(frozen=True, slots=True)
class SearchResponse:
    """
    One completed global search.

    ``results`` is the full, globally sorted match set - never a page and
    never a capped candidate list. ``counts`` lists every content type,
    including those that contributed nothing, so a caller can render an
    overview without special-casing absence.

    ``query`` is what the visitor typed. ``answered_query`` is what the results
    are for: usually the same, but when nothing matched, a corrected spelling
    or the same words with any of them being enough. A page has to say so.
    """

    query: NormalizedSearchQuery
    language_code: str
    results: tuple[SearchResult, ...]
    counts: tuple[SearchKindCount, ...]
    #: Explained terms, shown apart from the results and never counted as one.
    glossary: tuple[GlossaryMatch, ...] = ()
    answered_query: NormalizedSearchQuery | None = None

    def __post_init__(self) -> None:
        if self.answered_query is None:
            object.__setattr__(self, "answered_query", self.query)

    @property
    def is_corrected(self) -> bool:
        return self.answered_query.value != self.query.value

    @property
    def has_named_term(self) -> bool:
        """A term contains the query itself, not only its explanation."""
        return any(match.is_named for match in self.glossary)

    @property
    def names_glossary_term(self) -> bool:
        """The visitor asked for a term itself, so its explanation comes first."""
        return any(match.is_the_query for match in self.glossary)

    @property
    def total_count(self) -> int:
        """Cannot drift from the results: it is derived, not stored."""
        return len(self.results)

    @property
    def is_empty(self) -> bool:
        return not self.results and not self.glossary

    def count_for(self, kind: SearchResultKind) -> int:
        for entry in self.counts:
            if entry.kind is kind:
                return entry.count
        return 0


def build_counts(results: tuple[SearchResult, ...]) -> tuple[SearchKindCount, ...]:
    """
    Counts results per content type, in COUNT_ORDER, including zeros.

    Derived from the final result list rather than queried separately, so the
    numbers cannot disagree with what is shown.
    """
    tally = dict.fromkeys(COUNT_ORDER, 0)
    for result in results:
        tally[result.kind] += 1
    return tuple(SearchKindCount(kind=kind, count=tally[kind]) for kind in COUNT_ORDER)


def empty_response(
    *, query: NormalizedSearchQuery, language_code: str
) -> SearchResponse:
    """A response carrying no results but the full set of zero counts."""
    return SearchResponse(
        query=query,
        language_code=language_code,
        results=(),
        counts=build_counts(()),
    )
