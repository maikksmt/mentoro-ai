"""
Corrects misspelt names, using only words a visitor can already see.

The vocabulary consists of public titles, tool names and glossary terms in the
requested language, read through the same querysets as the search itself. A
word from a draft can therefore never appear as a correction.
"""
from __future__ import annotations

import re
from collections.abc import Iterable

from catalog.models import Tool, ToolTranslation
from core.projections import public_content_value_expression
from glossary.models import GlossaryTerm
from guides.models import Guide, GuideTranslation
from prompts.models import Prompt, PromptTranslation
from search.query import NormalizedSearchQuery, normalize_search_query
from usecases.models import UseCase, UseCaseTranslation

#: With three letters, almost every word is close to another one.
MIN_WORD_LENGTH = 4

#: Longer input is a question. Its words are rarely names, and a "corrected"
#: sentence reads like a mistake of ours.
MAX_WORDS = 3

#: From this length on, two mistakes in a word are still a mistake and not
#: another word.
TWO_MISTAKES_FROM = 8

_EDITORIAL = (
    (Guide, GuideTranslation),
    (Prompt, PromptTranslation),
    (UseCase, UseCaseTranslation),
)


def public_vocabulary(language_code: str) -> frozenset[str]:
    """
    The names in public titles, tools and glossary terms: words that begin with
    a capital or contain one. Others ("lassen", "without") are what a correct
    word would be mistaken for.
    """
    names: list[str | None] = [
        *ToolTranslation.objects.filter(
            language_code=language_code, master_id__in=Tool.objects.public().values("pk")
        ).values_list("name", flat=True),
        *GlossaryTerm.objects.filter(language=language_code).values_list("term", flat=True),
    ]
    for model, translation_model in _EDITORIAL:
        title = public_content_value_expression(
            translation_model, "title", language_code=language_code
        )
        names += (
            model.objects.visible_in_language(language_code)
            .annotate(public_title=title)
            .values_list("public_title", flat=True)
        )
    return names_in(names)


def names_in(titles: Iterable[str | None]) -> frozenset[str]:
    """The words in ``titles`` a misspelt word may be corrected to."""
    return frozenset(
        word
        for name in titles
        for word in re.findall(r"[^\W_]+", name or "")
        if len(word) >= MIN_WORD_LENGTH and word != word.lower()
    )


def correct_query(
    query: NormalizedSearchQuery, vocabulary: frozenset[str]
) -> NormalizedSearchQuery | None:
    """`query` with misspelt words replaced, or None if there is nothing to fix."""
    if query.has_operators or not 1 <= len(query.words) <= MAX_WORDS:
        return None
    # Sorted, so that two spellings of one word always give the same answer.
    spellings = {word.lower(): word for word in sorted(vocabulary)}

    corrected = [_closest(word, spellings) or word for word in query.words]
    if corrected == list(query.words):
        # "chat gtp": no single word is wrong enough, the name as a whole is.
        whole = _closest(query.joined, spellings) if len(query.words) > 1 else None
        if whole is None:
            return None
        corrected = [whole]
    return normalize_search_query(" ".join(corrected))


def _closest(word: str, spellings: dict[str, str]) -> str | None:
    folded = word.lower()
    if len(folded) < MIN_WORD_LENGTH:
        return None
    if folded in spellings:
        return None
    allowed = 2 if len(folded) >= TWO_MISTAKES_FROM else 1
    # The first letter is hardly ever wrong, and a different one mostly means a
    # different word: "Motion" is not "Notion".
    distances = {
        known: _mistakes(folded, known, wrong_letter=1 if allowed == 2 else 2)
        for known in spellings
        if known[0] == folded[0] and abs(len(known) - len(folded)) <= allowed
    }
    best = min(distances, key=lambda known: (distances[known], known), default=None)
    if best is None or distances[best] > allowed:
        return None
    # The same word with another ending is not a mistake, and the search has
    # already looked for it.
    if best.startswith(folded) or folded.startswith(best):
        return None
    return spellings[best]


def _mistakes(typed: str, known: str, *, wrong_letter: int) -> int:
    """
    Letters missing, added, wrong or swapped with their neighbour.

    ``wrong_letter`` is what a wrong one counts: in a short word it mostly makes
    another word ("Nation", "Notion").
    """
    before: list[int] = []
    previous: list[int] = []
    row = list(range(len(known) + 1))
    for i, letter in enumerate(typed, start=1):
        before, previous, row = previous, row, [i]
        for j, other in enumerate(known, start=1):
            cost = min(previous[j] + 1, row[j - 1] + 1, previous[j - 1] + wrong_letter * (letter != other))
            if i > 1 and j > 1 and letter == known[j - 2] and typed[i - 2] == other:
                cost = min(cost, before[j - 2] + 1)
            row.append(cost)
    return row[-1]
