"""
Glossary terms: an addition to the global search, and the glossary's own.

Not an adapter in the registry on purpose: well over a hundred definitions per
language would push the guides, prompts and tools down their own result list.
Someone who types "token" still wants the explanation first, so the terms are
found by the same rules and shown in a block of their own.

:func:`find_terms` is the one place that decides which terms answer a query and
in which order. The global search shows the best three of them, the glossary
page all.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from urllib.parse import urlencode

from django.contrib.postgres.search import SearchVector
from django.db.models import F, Q
from django.urls import reverse
from django.utils.translation import override

from glossary.models import GlossaryTerm
from glossary.names import fold, names_of, sort_key, topic_key, topic_name
from search.fts import SearchTerms, require_postgresql, resolve_search_config
from search.query import NormalizedSearchQuery, normalize_search_query
from search.ranking import (
    RANK_PRECISION,
    SearchMatchTier,
    begins_a_word,
    covers_title,
    determine_title_tier,
)
from search.snippets import build_search_snippet
from search.spelling import correct_query, names_in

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
    #: The field of knowledge the term belongs to, and more about the query in it.
    topic: str = ""
    topic_url: str = ""


@dataclass(frozen=True, slots=True)
class FoundTerm:
    pk: int
    term: str
    slug: str
    short_definition: str
    #: How directly the name is what was typed; None: only the text mentions it.
    tier: SearchMatchTier | None
    category: str = ""


@dataclass(frozen=True, slots=True)
class GlossaryAnswer:
    """What the glossary page shows for a query."""

    terms: tuple[FoundTerm, ...]
    #: Usually the query as typed, else the reading that found something.
    answered_query: NormalizedSearchQuery
    is_corrected: bool = False


def _is_named(term: str, query: NormalizedSearchQuery) -> bool:
    """The query begins a word of the term, or is half of it: "fenster" in
    "Kontextfenster"."""
    return begins_a_word(query.value, term) or covers_title(term, query, share=0.5)


def _tier(names: tuple[str, ...], query: NormalizedSearchQuery) -> SearchMatchTier:
    tiers = [determine_title_tier(name, query) for name in names]
    return max((tier for tier in tiers if tier), default=SearchMatchTier.FULL_TEXT)


def find_terms(
    *, query: NormalizedSearchQuery, language_code: str, browsing: bool = False
) -> list[FoundTerm]:
    """
    All terms in ``language_code`` that answer ``query``, best first.

    A name that is the query, begins with it or contains it comes before a
    mention in a definition. Named terms follow the alphabet, the others their
    rank, in which a short definition weighs more than a long one.

    ``browsing`` is for the glossary page, where somebody looks around: topics
    count as well, and two letters find what begins with them.
    """
    config = resolve_search_config(language_code)
    require_postgresql()
    terms = SearchTerms(query, config=config)
    vector = (
        SearchVector("term", config=config, weight="A")
        + SearchVector("short_definition", config=config, weight="B")
        # PostgreSQL recognizes HTML tags and leaves them out, attributes included.
        + SearchVector("long_definition", config=config, weight="C")
    )
    if browsing:
        vector += SearchVector("category", config=config, weight="D")
    rows = GlossaryTerm.objects.filter(language=language_code)
    if browsing and len(query.joined) == 2 and terms.lenient is not None:
        # Too short for the full-text search, which would find nothing between
        # the first letter and the third.
        rows = rows.annotate(search_vector=vector).filter(
            Q(search_vector=terms.either) | Q(term__iregex=rf"\m{query.joined}")
        )
    else:
        rows = terms.filter(rows, vector=vector, title=F("term"))
    rows = rows.annotate(rank=terms.rank(vector)).order_by().values_list(
        "pk", "term", "slug", "short_definition", "category", "rank"
    )

    plain = replace(query, value=fold(query.value))
    found = []
    for pk, term, slug, definition, category, rank in rows:
        name = fold(term)
        is_named = _is_named(name, plain)
        # Letters inside a longer word are no match: "nation" in "Halluzination".
        if is_named or rank:
            tier = _tier(tuple(map(fold, names_of(term))), plain) if is_named else None
            order = (-(tier or 0), 0 if tier else -round(rank, RANK_PRECISION), sort_key(term), pk)
            found.append((order, FoundTerm(pk, term, slug, definition, tier, category)))
    return [term for _order, term in sorted(found, key=lambda pair: pair[0])]


#: "ueberwachtes", as people type without the letter ü.
_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue"})


def _spelled_out(query: NormalizedSearchQuery, term_names: list[str]) -> NormalizedSearchQuery | None:
    """The query with umlauts, where a term is written with them."""
    known = {
        word.translate(_UMLAUTS): word
        for name in term_names
        for word in name.casefold().split()
        if word != word.translate(_UMLAUTS)
    }
    value = query.value.casefold()
    for spelled, word in known.items():
        for typed in value.split():
            if len(typed) > 3 and spelled.startswith(typed):
                value = value.replace(typed, _same_length(word, typed))
    return None if value == query.value.casefold() else normalize_search_query(value)


def _same_length(word: str, typed: str) -> str:
    """As much of ``word`` as ``typed`` spells out."""
    return next(word[:end] for end in range(len(word) + 1) if len(word[:end].translate(_UMLAUTS)) >= len(typed))


def answer(
    *, query: NormalizedSearchQuery, language_code: str, names: Callable[[], list[str]]
) -> GlossaryAnswer:
    """
    The terms for the glossary page. If nothing matches, it tries what the
    global search tries: another spelling, then any of the words. ``names``
    provides the names of all terms in this language, asked for only then.
    """
    def find(reading):
        return tuple(find_terms(query=reading, language_code=language_code, browsing=True))

    if found := find(query):
        return GlossaryAnswer(found, query)
    known = names()
    spelled = _spelled_out(query, known)
    if spelled and (found := find(spelled)):
        return GlossaryAnswer(found, spelled)
    corrected = correct_query(query, names_in(known))
    if corrected and corrected.is_searchable and (found := find(corrected)):
        return GlossaryAnswer(found, corrected, is_corrected=True)
    if len(query.words) > 1 and not query.has_operators:
        # A single letter, as in "e-mail", stands in every other definition.
        any_word = replace(query, value=" ".join(word for word in query.words if len(word) > 1), any_word=True)
        if any_word.value and (found := find(any_word)):
            return GlossaryAnswer(found, any_word)
    return GlossaryAnswer((), query)


def _topic_url(query: NormalizedSearchQuery, category: str) -> str:
    key = topic_key(category)
    return f"{reverse('glossary:list')}?{urlencode({'q': query.value, 'category': key})}" if key else ""


def search_glossary(
    *, query: NormalizedSearchQuery, language_code: str
) -> tuple[GlossaryMatch, ...]:
    """The best matching terms in `language_code`, named ones first."""
    found = find_terms(query=query, language_code=language_code)[:MAX_GLOSSARY_MATCHES]
    with override(language_code):
        return tuple(
            GlossaryMatch(
                term=match.term,
                definition=build_search_snippet(match.short_definition, query=query),
                url=reverse("glossary:detail", kwargs={"slug": match.slug}),
                is_named=match.tier is not None,
                is_the_query=any(covers_title(name, query, share=2 / 3) for name in names_of(match.term)),
                topic=topic_name(match.category),
                topic_url=_topic_url(query, match.category),
            )
            for match in found
        )
