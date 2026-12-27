"""
Glossary terms as an addition to the global search.

Not an adapter in the registry on purpose: well over a hundred definitions per
language would push the guides, prompts and tools down their own result list.
Someone who types "token" still wants the explanation first, so the terms are
found by the same rules and shown in a block of their own.
"""
from __future__ import annotations

from dataclasses import dataclass

from django.contrib.postgres.search import SearchVector
from django.db.models import F
from django.urls import reverse
from django.utils.translation import override

from glossary.models import GlossaryTerm
from search.fts import SearchTerms, require_postgresql, resolve_search_config
from search.query import NormalizedSearchQuery
from search.ranking import RANK_PRECISION, covers_title, determine_title_tier
from search.snippets import build_search_snippet

#: More belongs on the glossary's own page, which the block links to.
MAX_GLOSSARY_MATCHES = 3


@dataclass(frozen=True, slots=True)
class GlossaryMatch:
    """One explained term. ``definition`` is plain text."""

    term: str
    definition: str
    url: str
    #: The term itself was searched for, not a word in its explanation.
    is_named: bool
    #: Little more than what was typed: "token", not "Chatbot" for "chat".
    is_the_query: bool = False


def search_glossary(
    *, query: NormalizedSearchQuery, language_code: str
) -> tuple[GlossaryMatch, ...]:
    """The best matching terms in `language_code`, named ones first."""
    config = resolve_search_config(language_code)
    require_postgresql()
    terms = SearchTerms(query, config=config)
    vector = (
        SearchVector("term", config=config, weight="A")
        + SearchVector("short_definition", config=config, weight="B")
        + SearchVector("long_definition", config=config, weight="C")
    )
    rows = terms.filter(
        GlossaryTerm.objects.filter(language=language_code), vector=vector, title=F("term")
    ).annotate(rank=terms.rank(vector))

    def order(row: GlossaryTerm):
        tier = determine_title_tier(row.term, query)
        return (-(tier or 0), -round(row.rank, RANK_PRECISION), row.term, row.pk)

    with override(language_code):
        return tuple(
            GlossaryMatch(
                term=row.term,
                definition=build_search_snippet(row.short_definition, query=query),
                url=reverse("glossary:detail", kwargs={"slug": row.slug}),
                is_named=determine_title_tier(row.term, query) is not None,
                is_the_query=covers_title(row.term, query, share=2 / 3),
            )
            for row in sorted(rows, key=order)[:MAX_GLOSSARY_MATCHES]
        )
