"""
Query normalization for the global search.

Pure Python: no database, no request, no active language, no Django models.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from enum import StrEnum

MIN_SEARCH_QUERY_LENGTH = 2
MAX_SEARCH_QUERY_LENGTH = 100


class SearchQueryIssue(StrEnum):
    """Why a raw query cannot be searched. `None` instead means "usable"."""

    EMPTY = "empty"
    TOO_SHORT = "too_short"
    TOO_LONG = "too_long"


def normalize_text(text: str) -> str:
    """
    Applies the shared text normalization used for queries, title comparison
    and snippet bodies: NFKC, control characters removed, whitespace collapsed.

    Whitespace control characters (tab, newline, ...) are category Cc too, so
    they are kept as separators here and folded into single spaces by the
    collapse step - only non-whitespace control characters (NUL, ESC, ...) are
    dropped outright.
    """
    normalized = unicodedata.normalize("NFKC", text)
    without_controls = "".join(
        char
        for char in normalized
        if char.isspace() or unicodedata.category(char) != "Cc"
    )
    return " ".join(without_controls.split())


#: "-word": without this word.
_EXCLUSION = re.compile(r"(?<!\S)-([^\W_]+)")


@dataclass(frozen=True, slots=True)
class NormalizedSearchQuery:
    """
    A user query after normalization, plus the reason it is unusable (if any).

    `value` stays display-ready: original casing, punctuation, hyphens,
    umlauts, accents and emoji are preserved. A too-long query is flagged
    rather than silently truncated, so the caller can say so instead of
    searching for something the user did not type.
    """

    value: str
    issue: SearchQueryIssue | None
    #: True asks for results with any of the words instead of all of them. The
    #: service turns to it only when nothing contains them all.
    any_word: bool = False

    @property
    def is_searchable(self) -> bool:
        return self.issue is None

    @property
    def has_operators(self) -> bool:
        """
        A quoted phrase or an exclusion: the visitor said exactly what they
        want, so nothing is added to it.
        """
        return '"' in self.value or bool(self.excluded_words)

    @property
    def words(self) -> tuple[str, ...]:
        """The words looked for: letters and digits only, casing kept."""
        return tuple(re.findall(r"[^\W_]+", _EXCLUSION.sub(" ", self.value)))

    @property
    def excluded_words(self) -> tuple[str, ...]:
        return tuple(_EXCLUSION.findall(self.value))

    @property
    def joined(self) -> str:
        """
        All words as one, lower case: "Chat GPT", "chat-gpt" and "ChatGPT" are
        the same name to the person typing it.
        """
        return "".join(self.words).lower()


def normalize_search_query(raw_query: str | None) -> NormalizedSearchQuery:
    """
    Normalizes `raw_query` and classifies it as searchable or not.

    Length is measured on the normalized value, so trailing whitespace or
    control characters never push a query over the limit.
    """
    value = normalize_text(raw_query or "")

    if not value:
        return NormalizedSearchQuery(value=value, issue=SearchQueryIssue.EMPTY)
    if len(value) < MIN_SEARCH_QUERY_LENGTH:
        return NormalizedSearchQuery(value=value, issue=SearchQueryIssue.TOO_SHORT)
    if len(value) > MAX_SEARCH_QUERY_LENGTH:
        return NormalizedSearchQuery(value=value, issue=SearchQueryIssue.TOO_LONG)
    return NormalizedSearchQuery(value=value, issue=None)
