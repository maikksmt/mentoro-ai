"""
What a glossary term is called, and where it stands in the alphabet.

Pure functions without database access. "Large Language Model (LLM)" goes by
two names, "GPU / TPU" as well, and a reader may type or write any of them.
Sorting happens here and not in the database, whose order depends on how the
server was set up: with the "C" collation, "Überwachtes Lernen" stands behind
"Z" and "EU AI Act" in front of "Edge AI".
"""
from __future__ import annotations

import re
import unicodedata

from django.utils.text import slugify

#: The letter of everything that begins with a digit or a sign.
OTHER = "0-9"
LETTERS = tuple(chr(code) for code in range(ord("A"), ord("Z") + 1))

_IN_BRACKETS = re.compile(r"\s*\(([^()]*)\)\s*")
_WORD = re.compile(r"[^\W_]+")
#: Topics carry the number of a former outline: "10. Trends & Konzepte".
_NUMBER = re.compile(r"^\s*\d+[.)]\s*")


def fold(text: str) -> str:
    """Without accents and umlauts, as German dictionaries sort: Ä like A."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def sort_key(term: str) -> tuple[str, str]:
    """Words in alphabetical order; case, umlauts and signs decide only ties."""
    return " ".join(_WORD.findall(fold(term).casefold())), term


def letter_of(term: str) -> str:
    """The entry of the A-Z navigation ``term`` belongs to."""
    first = next(iter(_WORD.findall(fold(term))), "")[:1].upper()
    return first if first in LETTERS else OTHER


def requested_letter(value: str) -> str:
    """The letter an address asks for, or "" if there is no such entry."""
    if value == OTHER:
        return OTHER
    folded = fold(value.strip()).upper()
    return folded if folded in LETTERS else ""


def topic_name(category: str) -> str:
    return _NUMBER.sub("", category).strip()


def topic_key(category: str) -> str:
    """The same for two spellings of one topic, and fit for an address."""
    return slugify(fold(topic_name(category)))


def _is_abbreviation(short: str, long: str) -> bool:
    initials = "".join(word[0] for word in _WORD.findall(long))
    return len(short) > 1 and fold(short).casefold() == fold(initials).casefold()


def names_of(term: str) -> tuple[str, ...]:
    """
    Every name that means exactly this term.

    A bracket counts only if it abbreviates the words before it: "NLP" is a
    name of "Natural Language Processing (NLP)", in "Token (NLP)" it says which
    kind of token is meant.
    """
    base = " ".join(_IN_BRACKETS.sub(" ", term).split())
    names = [term, *(part.strip() for part in base.split(" / "))]
    names += [short for short in _IN_BRACKETS.findall(term) if _is_abbreviation(short, base)]
    return tuple(dict.fromkeys(name for name in names if name))
