"""Template access to the search kind presentations."""
import re

from django import template
from django.utils.html import format_html, format_html_join

from search.presentation import presentation_for
from search.query import NormalizedSearchQuery

register = template.Library()


@register.simple_tag
def search_kind_label(kind):
    """Singular term for a result badge."""
    return presentation_for(kind).label


@register.simple_tag
def search_kind_plural_label(kind):
    """Plural term for the per-type counts."""
    return presentation_for(kind).plural_label


@register.simple_tag
def search_kind_badge_class(kind):
    """Existing project badge class for a content kind."""
    return presentation_for(kind).badge_class


#: In a longer question, short words ("ist", "the") say nothing about a hit.
_MIN_MARKED_LENGTH = 4


@register.filter
def mark_words(text: str, query: NormalizedSearchQuery):
    """
    Marks where the words of the query begin a word in `text`.

    Every piece is escaped on its own, so neither the text nor the query can
    bring markup into the page.
    """
    words = [word for word in query.words if len(query.words) == 1 or len(word) >= _MIN_MARKED_LENGTH]
    if not words:
        return text
    pattern = "|".join(re.escape(word) for word in sorted(words, key=len, reverse=True))
    # The capturing group makes every second piece a match.
    pieces = re.split(rf"(?<![^\W_])({pattern})", text, flags=re.IGNORECASE)
    return format_html_join(
        "",
        "{}",
        ((format_html("<mark>{}</mark>", piece) if index % 2 else piece,)
         for index, piece in enumerate(pieces)),
    )
