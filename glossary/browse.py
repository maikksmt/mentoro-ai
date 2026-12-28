"""
The glossary page: which terms it lists, and what its filters offer.

Search and topic say what someone is looking for, the letter narrows that
down. So a new search or topic starts without a letter, while a letter keeps
search and topic. Everything is part of the address.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from functools import cached_property
from itertools import groupby
from urllib.parse import urlencode

from glossary.models import GlossaryTerm
from glossary.names import (
    LETTERS,
    OTHER,
    letter_of,
    requested_letter,
    sort_key,
    topic_key,
    topic_name,
)
from search.glossary import GlossaryAnswer, answer
from search.query import NormalizedSearchQuery, normalize_search_query


@dataclass(frozen=True, slots=True)
class Entry:
    """As much of a term as sorting and filtering need."""

    pk: int
    term: str
    letter: str
    topic: str


@dataclass(frozen=True, slots=True)
class Topic:
    key: str
    name: str
    count: int


@dataclass(frozen=True, slots=True)
class Letter:
    name: str
    count: int
    url: str


@dataclass
class Glossary:
    """The terms of one language as one request asks for them."""

    language: str
    q: str = ""
    category: str = ""
    letter: str = ""
    query: NormalizedSearchQuery = field(init=False)

    def __post_init__(self):
        self.query = normalize_search_query(self.q)
        self.q = self.query.value
        self.letter = requested_letter(self.letter)
        # Unknown in this language, for example after switching it.
        self.category = self.category if self.category in self._topic_names else ""

    @cached_property
    def _rows(self) -> list[tuple[int, str, str]]:
        return list(
            GlossaryTerm.objects.filter(language=self.language).order_by().values_list("pk", "term", "category")
        )

    @cached_property
    def entries(self) -> list[Entry]:
        """All terms in alphabetical order, without their texts."""
        return [
            Entry(pk, term, letter_of(term), topic_key(category))
            for pk, term, category in sorted(self._rows, key=lambda row: (sort_key(row[1]), row[0]))
        ]

    @cached_property
    def _topic_names(self) -> dict[str, str]:
        """One topic can be stored in several spellings; the most common is shown."""
        names: dict[str, str] = {}
        for name, _count in Counter(topic_name(category) for _pk, _term, category in self._rows).most_common():
            if key := topic_key(name):
                names.setdefault(key, name)
        return names

    @property
    def is_searching(self) -> bool:
        return self.query.is_searchable

    @cached_property
    def answer(self) -> GlossaryAnswer | None:
        if not self.is_searching:
            return None
        return answer(
            query=self.query, language_code=self.language, names=lambda: [entry.term for entry in self.entries]
        )

    @cached_property
    def _found(self) -> list[Entry]:
        """Before topic and letter: everything, or the search results by relevance."""
        if self.answer is None:
            return self.entries
        known = {entry.pk: entry for entry in self.entries}
        return [known[match.pk] for match in self.answer.terms if match.pk in known]

    @cached_property
    def _in_topic(self) -> list[Entry]:
        return [entry for entry in self._found if not self.category or entry.topic == self.category]

    @cached_property
    def results(self) -> list[Entry]:
        return [entry for entry in self._in_topic if not self.letter or entry.letter == self.letter]

    @property
    def topic(self) -> str:
        return self._topic_names.get(self.category, "")

    @property
    def topics(self) -> list[Topic]:
        """All topics of this language. Not only those of the current search:
        the choice stays on the page while the search goes on."""
        counts = Counter(entry.topic for entry in self.entries)
        return sorted(
            (Topic(key, name, counts[key]) for key, name in self._topic_names.items()),
            key=lambda topic: sort_key(topic.name),
        )

    @property
    def letters(self) -> list[Letter]:
        counts = Counter(entry.letter for entry in self._in_topic)
        names = [*LETTERS, OTHER] if any(entry.letter == OTHER for entry in self.entries) else LETTERS
        return [Letter(name, counts[name], self.url(letter=name)) for name in names]

    @property
    def is_filtered(self) -> bool:
        return bool(self.q or self.category or self.letter)

    def url(self, **changes) -> str:
        """The query string of this view with some values changed. Page 1 again."""
        values = {"q": self.q, "category": self.category, "letter": self.letter, **changes}
        return "?" + urlencode({name: value for name, value in values.items() if value})

    @property
    def url_without_letter(self) -> str:
        return self.url(letter="")

    @property
    def url_without_topic(self) -> str:
        return self.url(category="", letter="")


def by_letter(terms: list[GlossaryTerm]) -> list[tuple[str, list[GlossaryTerm]]]:
    return [(letter, list(group)) for letter, group in groupby(terms, key=lambda term: letter_of(term.term))]
