"""
Shared PostgreSQL full-text search configuration.

Every adapter resolves its text search configuration and builds its query
through this module, so ranks stay comparable across content types.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from django.contrib.postgres.search import (
    SearchConfig,
    SearchQuery,
    SearchRank,
    SearchVectorCombinable,
    SearchVectorExact,
    SearchVectorField,
)
from django.db import connection
from django.db.models import (
    Expression,
    FloatField,
    Func,
    JSONField,
    Q,
    QuerySet,
    TextField,
    Value,
)
from django.db.models.expressions import RawSQL
from django.db.models.functions import Lower
from django.db.models.lookups import Contains, IRegex, Regex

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

    def score(
        self, queryset: QuerySet, *, title, vectors: Sequence[Expression], short_beginnings: bool = False
    ) -> dict[int, Score]:
        """
        The rows of ``queryset`` that match in one of the ``vectors`` or inside a
        word of ``title``, by primary key. ``vectors`` are the searchable fields.

        Breaking a long text into words is what a search spends its time on, so
        it happens once per row and field, and everything else uses the result.
        """
        whole = RawSQL("document.whole", [], output_field=SearchVectorField())
        parts = [
            RawSQL(f"part.field_{n}", [], output_field=SearchVectorField())  # nosec B611  # a number, no input
            for n in range(len(vectors))
        ]
        scores = _Scores(
            condition=self._found_in(
                whole, RawSQL("part.title", [], output_field=TextField()), short_beginnings=short_beginnings
            ),
            ranks=[self._rank(whole), *(self._field_rank(part) for part in parts)],
            title=title,
            vectors=vectors,
        )
        # Through the primary key: a queryset with joins can hold a row twice.
        rows = (
            queryset.model._base_manager.filter(pk__in=queryset.order_by().values("pk"))
            .order_by()
            .values_list("pk", scores)
        )
        return {pk: Score(found[0], tuple(found[1:])) for pk, found in rows if found is not None}

    def _found_in(self, whole, title, *, short_beginnings: bool) -> Q:
        """
        Filtering runs on the @@ match operator, never on rank > 0: ts_rank
        awards partial credit for a query the document does not satisfy, so
        "machine bicycle" would find a document containing only "machine".
        """
        found = Q(SearchVectorExact(whole, self.either))
        joined = self.query.joined
        if self.lenient is None:
            return found
        if len(joined) >= MIN_INFIX_LENGTH:
            # Full-text search sees one word where people see two:
            # "assistent" in "Schreibassistent", "email" in "E-Mail".
            found |= Q(Contains(joined_text(title), joined))
        elif len(joined) >= MIN_PREFIX_LENGTH:
            # A short word is inside many others by accident ("rag" in
            # "Fragen"), so its beginning has to be visible: "GPT" in "ChatGPT".
            found |= Q(Regex(title, f"[[:lower:]]({joined.upper()}|{joined.capitalize()})"))
        elif short_beginnings and len(joined) == 2:
            # Too short for the full-text search, which would find nothing
            # between the first letter and the third.
            found |= Q(IRegex(title, rf"\m{joined}"))
        return found

    def _rank(self, vector):
        """
        Between 0 and 1. Whole words count twice: they are part of both ranks,
        the beginning of a word only of the second.
        """
        exact = SearchRank(vector, self.exact, normalization=SEARCH_RANK_NORMALIZATION)
        if self.lenient is None:
            return exact
        lenient = SearchRank(vector, self.lenient, normalization=SEARCH_RANK_NORMALIZATION)
        return (exact + lenient) / Value(2.0, output_field=FloatField())

    def _field_rank(self, vector) -> SearchRank:
        """How much one field contributes - only to compare fields of one row."""
        return SearchRank(vector, self.either, normalization=SEARCH_RANK_NORMALIZATION)


@dataclass(frozen=True, slots=True)
class Score:
    """How well one row answers the query."""

    rank: float
    #: One rank per vector, in the order given: which field matched best.
    fields: tuple[float, ...]


class _Scores(Expression):
    """
    The ranks of a row as a JSON array, or NULL if it does not match.

    ``condition`` and ``ranks`` refer to ``part`` and ``document``, the two
    inner tables. OFFSET 0 is what makes PostgreSQL compute them first; without
    it, the vectors would be put back into every place that names them.
    """

    output_field = JSONField()

    def __init__(self, *, condition, ranks, title, vectors) -> None:
        super().__init__()
        self.ranks = len(ranks)
        self.expressions = [condition, *ranks, title, *vectors]

    def get_source_expressions(self):
        return self.expressions

    def set_source_expressions(self, exprs):
        self.expressions = exprs

    def as_sql(self, compiler, connection):
        # In the order of the statement, so the parameters follow it as well.
        compiled = [compiler.compile(expression) for expression in self.expressions]
        condition, *others = [sql for sql, _params in compiled]
        ranks, (title, *vectors) = others[:self.ranks], others[self.ranks:]
        fields = [f"field_{n}" for n in range(len(vectors))]
        columns = ", ".join(f"{vector} AS {field}" for vector, field in zip(vectors, fields, strict=True))
        whole = " || ".join(f"part.{field}" for field in fields)
        # Compiled expressions and fixed names; every value is a parameter.
        sql = f"""(
            SELECT CASE WHEN {condition} THEN jsonb_build_array({", ".join(ranks)}) END
            FROM (SELECT {title} AS title, {columns} OFFSET 0) AS part
            CROSS JOIN LATERAL (SELECT {whole} AS whole OFFSET 0) AS document
        )"""  # nosec B608
        return sql, tuple(param for _sql, params in compiled for param in params)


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
