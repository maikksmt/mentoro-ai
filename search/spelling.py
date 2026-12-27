"""
Corrects misspelt names, using only words a visitor can already see.

The vocabulary consists of public titles, tool names and glossary terms in the
requested language, read through the same querysets as the search itself. A
word from a draft can therefore never appear as a correction.
"""
from __future__ import annotations

import re
from difflib import get_close_matches

from catalog.models import Tool, ToolTranslation
from compare.models import Comparison, ComparisonTranslation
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

#: Similarity from 0 to 1. Lets one or two letters be wrong, swapped or missing.
MIN_SIMILARITY = 0.8

_EDITORIAL = (
    (Guide, GuideTranslation),
    (Prompt, PromptTranslation),
    (UseCase, UseCaseTranslation),
    (Comparison, ComparisonTranslation),
)


def public_vocabulary(language_code: str) -> frozenset[str]:
    """Every word in a public title, tool name or glossary term."""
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
    return frozenset(
        word
        for name in names
        for word in re.findall(r"[^\W_]+", name or "")
        if len(word) >= MIN_WORD_LENGTH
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
    matches = get_close_matches(folded, spellings, n=1, cutoff=MIN_SIMILARITY)
    # The same word with another ending is not a mistake, and the search has
    # already looked for it.
    if not matches or matches[0].startswith(folded) or folded.startswith(matches[0]):
        return None
    return spellings[matches[0]]
