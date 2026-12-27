"""
Comparison search adapter.

"ChatGPT vs Claude" is what people type, so the names of the compared tools
count like a summary, and what the comparison says about each tool like body
text. Only tools that are public and translated in the requested language are
included, as on the page itself - see :mod:`search.adapters.published`.

This adapter is independent of the language-hardened comparison list search in
compare/views.py; that view is untouched.
"""
from __future__ import annotations

from compare.models import Comparison, ComparisonTranslation
from search.adapters.editorial import (
    NEVER_AS_SNIPPET,
    EditorialSearchField,
    search_editorial,
)
from search.adapters.published import comparison_entries, comparison_tools
from search.query import NormalizedSearchQuery
from search.result_types import SearchMatchedField, SearchResult, SearchResultKind

COMPARISON_SEARCH_FIELDS: tuple[EditorialSearchField, ...] = (
    EditorialSearchField("title", "A", SearchMatchedField.TITLE, snippet_priority=999),
    EditorialSearchField("intro", "B", SearchMatchedField.SUMMARY, snippet_priority=1),
    EditorialSearchField("body", "C", SearchMatchedField.BODY, snippet_priority=2),
    EditorialSearchField(
        "tools", "B", SearchMatchedField.METADATA, snippet_priority=NEVER_AS_SNIPPET, source=comparison_tools
    ),
    EditorialSearchField(
        "entries", "C", SearchMatchedField.BODY, snippet_priority=3, source=comparison_entries
    ),
)


class ComparisonSearchAdapter:
    """Finds published comparisons through PostgreSQL full-text search."""

    kind = SearchResultKind.COMPARISON

    def search(
        self,
        *,
        query: NormalizedSearchQuery,
        language_code: str,
    ) -> tuple[SearchResult, ...]:
        # ComparisonQuerySet.visible_in_language() builds on visible_on_site()
        # since Beta 11.9, matching guides and prompts. Search mirrors
        # whatever the model decides; it never defines its own rule.
        return search_editorial(
            queryset=Comparison.objects.visible_in_language(language_code),
            translation_model=ComparisonTranslation,
            kind=self.kind,
            fields=COMPARISON_SEARCH_FIELDS,
            query=query,
            language_code=language_code,
        )
