"""Short texts of the page in both languages, side by side."""

from dataclasses import dataclass

from django.utils.translation import get_language

LANGUAGES = ("de", "en")


def current_language() -> str:
    """The language of the page; English for anything the page is not written in."""
    language = (get_language() or "en")[:2]
    return language if language in LANGUAGES else "en"


@dataclass(frozen=True)
class T:
    """A text in German and English that renders in the active language.

    For facts about the content (titles, captions, profiles). Labels of the
    interface go through gettext like everywhere else in the project.
    """

    de: str
    en: str

    def __str__(self) -> str:
        return getattr(self, current_language())
