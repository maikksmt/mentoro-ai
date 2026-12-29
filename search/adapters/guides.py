"""
Guide search adapter.

Searches only what a visitor can actually read on the public guide detail page
in the requested language: the published ``live_i18n`` revision, falling back
to the current translation only where no snapshot exists at all. A draft
title, intro, body or slug is never a search source and never reaches a
result.

The sections hold most of what a long guide says. They, the categories and the
names of linked tools come from the published snapshot as well - see
:mod:`search.adapters.published`.
"""
from __future__ import annotations

from guides.models import Guide, GuideTranslation
from search.adapters.editorial import (
    NEVER_AS_SNIPPET,
    EditorialSearchField,
    search_editorial,
)
from search.adapters.published import (
    category_topics,
    guide_categories,
    guide_sections,
    linked_tools,
)
from search.query import NormalizedSearchQuery
from search.result_types import (
    SearchFacet,
    SearchMatchedField,
    SearchResult,
    SearchResultKind,
)

GUIDE_SEARCH_FIELDS: tuple[EditorialSearchField, ...] = (
    EditorialSearchField("title", "A", SearchMatchedField.TITLE, snippet_priority=999),
    EditorialSearchField("intro", "B", SearchMatchedField.SUMMARY, snippet_priority=1),
    EditorialSearchField("body", "C", SearchMatchedField.BODY, snippet_priority=2),
    EditorialSearchField(
        "sections", "C", SearchMatchedField.BODY, snippet_priority=3, source=guide_sections
    ),
    EditorialSearchField(
        "categories", "D", SearchMatchedField.METADATA, snippet_priority=NEVER_AS_SNIPPET, source=guide_categories
    ),
    EditorialSearchField(
        "tools", "D", SearchMatchedField.RELATED, snippet_priority=NEVER_AS_SNIPPET, source=linked_tools(Guide)
    ),
)


class GuideSearchAdapter:
    """Finds published guides through PostgreSQL full-text search."""

    kind = SearchResultKind.GUIDE

    def search(
        self,
        *,
        query: NormalizedSearchQuery,
        language_code: str,
    ) -> tuple[SearchResult, ...]:
        return search_editorial(
            queryset=Guide.objects.visible_in_language(language_code),
            translation_model=GuideTranslation,
            kind=self.kind,
            fields=GUIDE_SEARCH_FIELDS,
            query=query,
            language_code=language_code,
            facet=SearchFacet.CATEGORY,
            topics=category_topics(Guide),
        )
