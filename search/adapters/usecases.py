"""
Use case search adapter.

``persona`` says who a use case is for ("Lehrkräfte"), which is how many
people look for one. It is read from the published snapshot; content published
before Beta 11.7 carries none there and is simply not found through it until it
is published again.
"""
from __future__ import annotations

from search.adapters.editorial import (
    NEVER_AS_SNIPPET,
    EditorialSearchField,
    search_editorial,
)
from search.adapters.published import category_topics, linked_tools
from search.query import NormalizedSearchQuery
from search.result_types import (
    SearchFacet,
    SearchMatchedField,
    SearchResult,
    SearchResultKind,
)
from usecases.models import UseCase, UseCaseTranslation

USE_CASE_SEARCH_FIELDS: tuple[EditorialSearchField, ...] = (
    EditorialSearchField("title", "A", SearchMatchedField.TITLE, snippet_priority=999),
    EditorialSearchField("intro", "B", SearchMatchedField.SUMMARY, snippet_priority=1),
    EditorialSearchField("body", "C", SearchMatchedField.BODY, snippet_priority=2),
    EditorialSearchField("outro", "C", SearchMatchedField.BODY, snippet_priority=3),
    EditorialSearchField(
        "persona", "B", SearchMatchedField.METADATA, snippet_priority=NEVER_AS_SNIPPET
    ),
    EditorialSearchField(
        "tools", "D", SearchMatchedField.RELATED, snippet_priority=NEVER_AS_SNIPPET, source=linked_tools(UseCase)
    ),
)


class UseCaseSearchAdapter:
    """Finds published use cases through PostgreSQL full-text search."""

    kind = SearchResultKind.USE_CASE

    def search(
        self,
        *,
        query: NormalizedSearchQuery,
        language_code: str,
    ) -> tuple[SearchResult, ...]:
        # UseCaseQuerySet.visible_in_language() builds on visible_on_site()
        # since Beta 11.7, matching guides and prompts. Search mirrors
        # whatever the model decides; it never defines its own rule.
        return search_editorial(
            queryset=UseCase.objects.visible_in_language(language_code),
            translation_model=UseCaseTranslation,
            kind=self.kind,
            fields=USE_CASE_SEARCH_FIELDS,
            query=query,
            language_code=language_code,
            facet=SearchFacet.CATEGORY,
            topics=category_topics(UseCase),
        )
