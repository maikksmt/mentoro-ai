"""
Shared PostgreSQL full-text search configuration.

Every adapter resolves its text search configuration and builds its query
through this module, so ranks stay comparable across content types.
"""
from __future__ import annotations

from django.contrib.postgres.search import (
    SearchConfig,
    SearchQuery,
    SearchRank,
    SearchVectorCombinable,
    SearchVectorField,
)
from django.db import connection
from django.db.models import FloatField, Func, Q, QuerySet, TextField, Value
from django.db.models.functions import Cast, Lower

from search.query import NormalizedSearchQuery

#: Project language -> PostgreSQL text search configuration. Both are shipped
#: with PostgreSQL; no extension is required.
POSTGRES_SEARCH_CONFIG_BY_LANGUAGE = {
    "en": "english",
    "de": "german",
}

#: ts_rank normalization, identical for every adapter.
#:
#: Bit 32 divides the rank by itself plus one, mapping any raw score into
#: [0, 1) without penalising document length. That bound is what makes ranks
#: from different content types comparable in one mixed result list, and it
#: removes any need for an adapter to rescale against its own maximum - which
#: would lift a weak hit from a small content type above a strong hit from a
#: large one. Length-dividing options (1, 2, 16) were rejected because they
#: would systematically disadvantage long guides against short tool blurbs.
SEARCH_RANK_NORMALIZATION = 32

#: websearch_to_tsquery: quoted phrases and leading "-" exclusions, and no
#: syntax error for any input. No hand-written query parser.
SEARCH_QUERY_TYPE = "websearch"


class UnsupportedSearchLanguage(ValueError):
    """Raised for a language with no PostgreSQL text search configuration."""


class SearchBackendUnavailable(RuntimeError):
    """Raised when the active database cannot serve full-text search."""


def resolve_search_config(language_code: str) -> str:
    """
    Returns the PostgreSQL text search configuration for `language_code`.

    Fails closed: an unknown language raises rather than silently falling back
    to 'english', which would stem German text with English rules and quietly
    return wrong results.
    """
    try:
        return POSTGRES_SEARCH_CONFIG_BY_LANGUAGE[language_code]
    except KeyError:
        supported = ", ".join(sorted(POSTGRES_SEARCH_CONFIG_BY_LANGUAGE))
        raise UnsupportedSearchLanguage(
            f"no search configuration for language {language_code!r} "
            f"(supported: {supported})"
        ) from None


def require_postgresql() -> None:
    """
    Fails closed on any non-PostgreSQL backend.

    There is deliberately no icontains fallback: it would silently degrade
    ranking, stemming and weighting into substring matching, and nothing in
    the result would say so.
    """
    if connection.vendor != "postgresql":
        raise SearchBackendUnavailable(
            f"full-text search requires PostgreSQL, got {connection.vendor!r}"
        )


def build_search_query(query: NormalizedSearchQuery, *, config: str) -> SearchQuery:
    """Builds the tsquery for an already-validated, searchable query."""
    if not query.is_searchable:
        raise ValueError(
            f"cannot build a search query for an unsearchable query "
            f"(issue={query.issue!r})"
        )
    text = " or ".join(query.words) if query.any_word else query.value
    return SearchQuery(text, config=config, search_type=SEARCH_QUERY_TYPE)


#: Shorter beginnings of words match half the dictionary ("ki" - "Kind").
MIN_PREFIX_LENGTH = 3

#: From this length on, a word is looked for inside other words of a title.
MIN_INFIX_LENGTH = 5

#: Three words joined are still a name ("stable diffusion xl"); more are a
#: sentence.
MAX_JOINED_WORDS = 3


#: Written both ways all the time, and no rule tells PostgreSQL they are one.
_SPELLINGS = {"email": "e-mail", "emails": "e-mail"}


def _lenient_term(word: str) -> str:
    if other := _SPELLINGS.get(word.lower()):
        return f"({word}:* | {other})"
    return f"{word}:*" if len(word) >= MIN_PREFIX_LENGTH else word


def build_lenient_query(query: NormalizedSearchQuery, *, config: str) -> SearchQuery | None:
    """
    The same words, understood more generously - or None if the visitor used
    quotes or exclusions and therefore means exactly what they typed.

    * The beginning of a word is enough: "chat" finds "ChatGPT".
    * Words typed apart also match written together: "chat gpt".
    * With ``any_word`` one of the words is enough.

    The operators are assembled here and never taken from the input: words
    consist of letters and digits only (:attr:`NormalizedSearchQuery.words`).
    """
    words = query.words
    if query.has_operators or not words:
        return None
    terms = [_lenient_term(word) for word in words]
    expression = (" | " if query.any_word else " & ").join(terms)
    if 1 < len(words) <= MAX_JOINED_WORDS and len(query.joined) >= MIN_PREFIX_LENGTH:
        expression = f"({expression}) | {query.joined}:*"
    return SearchQuery(expression, config=config, search_type="raw")


class SearchTerms:
    """
    One visitor query, ready for the database: what matches and how well.

    Shared by all adapters, so "chat" means the same for a tool and a guide.
    """

    def __init__(self, query: NormalizedSearchQuery, *, config: str) -> None:
        self.query = query
        self.exact = build_search_query(query, config=config)
        for word in query.excluded_words:
            # As generous as a search for the word: "-chat" leaves out ChatGPT.
            self.exact &= ~SearchQuery(f"{word}:*", config=config, search_type="raw")
        self.lenient = build_lenient_query(query, config=config)
        self.either = self.exact if self.lenient is None else self.exact | self.lenient

    def filter(self, queryset: QuerySet, *, vector, title) -> QuerySet:
        """
        Keeps the rows that match in ``vector`` or inside a word of ``title``.

        Filtering runs on the @@ match operator, never on rank > 0: ts_rank
        awards partial credit for a query the document does not satisfy, so
        "machine bicycle" would find a document containing only "machine".
        """
        found = Q(search_vector=self.either)
        annotations = {"search_vector": vector}
        joined = self.query.joined
        if self.lenient is not None and len(joined) >= MIN_INFIX_LENGTH:
            # Full-text search sees one word where people see two:
            # "assistent" in "Schreibassistent", "email" in "E-Mail".
            annotations["search_title"] = joined_text(title)
            found |= Q(search_title__contains=joined)
        elif self.lenient is not None and len(joined) >= MIN_PREFIX_LENGTH:
            # A short word is inside many others by accident ("rag" in
            # "Fragen"), so its beginning has to be visible: "GPT" in "ChatGPT".
            annotations["search_title"] = Cast(title, TextField())
            found |= Q(
                search_title__regex=f"[[:lower:]]({joined.upper()}|{joined.capitalize()})"
            )
        return queryset.annotate(**annotations).filter(found)

    def rank(self, vector):
        """
        Between 0 and 1. Whole words count twice: they are part of both ranks,
        the beginning of a word only of the second.
        """
        exact = SearchRank(vector, self.exact, normalization=SEARCH_RANK_NORMALIZATION)
        if self.lenient is None:
            return exact
        lenient = SearchRank(vector, self.lenient, normalization=SEARCH_RANK_NORMALIZATION)
        return (exact + lenient) / Value(2.0, output_field=FloatField())

    def field_rank(self, vector) -> SearchRank:
        """How much one field contributes - only to compare fields of one row."""
        return SearchRank(vector, self.either, normalization=SEARCH_RANK_NORMALIZATION)


def joined_text(expression) -> Func:
    """The database twin of :attr:`NormalizedSearchQuery.joined`."""
    return Func(
        Lower(expression),
        Value(r"[[:space:][:punct:]]+"),
        Value(""),
        Value("g"),
        function="regexp_replace",
        output_field=TextField(),
    )


class JsonSearchVector(SearchVectorCombinable, Func):
    """
    A weighted vector of all texts inside a JSON value.

    PostgreSQL walks through the value itself. Casting it to text instead would
    index quotes and escapes along with the words.
    """

    function = "to_tsvector"
    template = "setweight(%(function)s('%(config_name)s'::regconfig, COALESCE(%(expressions)s, '[]'::jsonb)), '%(weight)s')"
    output_field = SearchVectorField()

    def __init__(self, expression, *, config: str, weight: str) -> None:
        # Both end up in the SQL text, so only known values are accepted.
        if config not in POSTGRES_SEARCH_CONFIG_BY_LANGUAGE.values() or weight not in set("ABCD"):
            raise ValueError(f"unknown configuration or weight: {config!r}, {weight!r}")
        super().__init__(expression, config_name=config, weight=weight)
        self.config = SearchConfig.from_parameter(config)
