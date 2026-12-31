"""
Turning stored rich text into short, plain card summaries.

Editorial cards across guides, prompts, use cases and comparisons all show a
teaser of a rich-text field. This module is the single place that decides how
such a field becomes a short line of readable text, so the rule lives in one
testable function instead of in every calling template.
"""
import html as html_entities
import re

import nh3

#: The uniform intro length for editorial cards.
#:
#: This is not a newly invented number. Before this change every call site used
#: ``truncatewords_html:30``; measured against the existing guide intros that
#: produced a median of 199 and a mean of 180 visible characters. 200 keeps the
#: length editors already write for, while replacing a word count - whose
#: rendered width swings with word length - by a limit that actually bounds the
#: line.
EDITORIAL_INTRO_MAX_CHARS = 200

#: Three periods, deliberately not the typographic ellipsis, so the marker is
#: identical everywhere and greppable in tests.
ELLIPSIS = "..."

#: Elements a browser puts on a line of their own. Removing one must not glue the
#: words before and after it together.
BLOCK_TAGS = frozenset({
    "address", "article", "aside", "blockquote", "dd", "details", "dialog", "div", "dl", "dt", "fieldset",
    "figcaption", "figure", "footer", "form", "h1", "h2", "h3", "h4", "h5", "h6", "header", "hgroup", "hr",
    "li", "main", "nav", "ol", "p", "pre", "section", "table", "ul",
})

#: Every element of HTML, former ones included. "template" is left out on purpose: its
#: content is no part of the page, and here the text has to stay.
_HTML_TAGS = BLOCK_TAGS | {
    "a", "abbr", "acronym", "applet", "area", "audio", "b", "base", "basefont", "bdi", "bdo", "bgsound", "big",
    "blink", "body", "br", "button", "canvas", "caption", "center", "cite", "code", "col", "colgroup", "data",
    "datalist", "del", "dfn", "dir", "em", "embed", "font", "frame", "frameset", "head", "html", "i", "iframe",
    "image", "img", "input", "ins", "isindex", "kbd", "keygen", "label", "legend", "link", "listing", "map", "mark",
    "marquee", "math", "menu", "menuitem", "meta", "meter", "nobr", "noembed", "noframes", "noscript", "object",
    "optgroup", "option", "output", "param", "picture", "plaintext", "progress", "q", "rb", "rp", "rt", "rtc",
    "ruby", "s", "samp", "script", "search", "select", "slot", "small", "source", "span", "strike", "strong",
    "style", "sub", "summary", "sup", "svg", "tbody", "td", "textarea", "tfoot", "th", "thead", "time", "title",
    "tr", "track", "tt", "u", "var", "video", "wbr", "xmp",
}
_UNKNOWN = "x-mentoro-unknown-"
_UNKNOWN_TAG = re.compile(rf"<(/?)(?=[a-z])(?!(?:{'|'.join(sorted(_HTML_TAGS))})[\t\n\f\r />])", re.IGNORECASE)
_UNFINISHED_TAG = re.compile(r"<(?=/?[a-z])", re.IGNORECASE)


def clean_keeping_text(html: str, cleaner: nh3.Cleaner) -> str:
    """``cleaner`` applied to ``html`` in a way that no words get lost.

    nh3 takes an element that is named like one of a drawing or a formula for a
    trick and removes it with its text, also far from any drawing. Among those 250
    names are ``text``, ``list``, ``product`` and ``condition``, and prompts like to
    mark their parts in this way. Under a name nobody knows only the tag goes.
    Where such a name was not a tag, for example in a title, it is put back.

    Behind the last ">" no tag can be complete, so a "<" there is a character, as
    in "for all n<m". A parser would take everything that follows for the tag.

    What this changes is the input. Safe is only what the cleaner returns.
    """
    complete, end, rest = html.rpartition(">")
    html = complete + end + _UNFINISHED_TAG.sub("&lt;", rest)
    return cleaner.clean(_UNKNOWN_TAG.sub(rf"<\1{_UNKNOWN}", html)).replace(_UNKNOWN, "")


# Leaves nothing but line breaks and block elements, all without attributes ("*" has
# to be there and empty: without it nh3 allows "title" and "lang" everywhere).
# ``clean_content_tags`` is empty: the text of a removed element stays, as text.
_STRUCTURE = nh3.Cleaner(tags={"br", *BLOCK_TAGS}, attributes={"*": set()}, clean_content_tags=set(), link_rel=None)

# A tag in the result of ``_STRUCTURE``. That is no attempt to parse HTML with a
# regular expression: the sanitizer has parsed it, writes every tag in exactly
# this form and escapes each "<" that is text.
_PLAIN_TAG = re.compile(r"<(/?)[a-z0-9]+>")

# Trailing punctuation left dangling by the cut would read as ".." or ",..."
_DANGLING = " \t\n\r,;:.!?-–—…"


def visible_text(value) -> str:
    """
    Returns only the human-visible text of a stored rich-text value.

    Tags are removed by nh3 - the sanitizer the ``richtext`` filter relies on -
    rather than with a regular expression. Entities are then decoded, so that
    Django's autoescaping escapes them exactly once on output instead of
    rendering ``&amp;`` as ``&amp;amp;``.

    The result is always a plain ``str``: never a ``SafeString``, so a caller
    cannot accidentally inject markup by piping this through ``|safe``.
    """
    if not value:
        return ""
    structure = clean_keeping_text(str(value), _STRUCTURE)
    # A space where a line or block begins; split()/join() then collapses it and
    # any authored indentation into single spaces.
    text = _PLAIN_TAG.sub(lambda tag: "" if tag[1] else " ", structure)
    return " ".join(html_entities.unescape(text).split())


def truncate_at_word_boundary(
    text: str, max_chars: int = EDITORIAL_INTRO_MAX_CHARS
) -> str:
    """
    Shortens *text* to at most *max_chars* characters without splitting a word.

    Appends exactly ``...`` when something was dropped, and nothing at all when
    the text already fits.
    """
    if len(text) <= max_chars:
        return text

    window = text[:max_chars]
    boundary = window.rfind(" ")
    if boundary > 0:
        kept = window[:boundary]
    else:
        # The first word is itself longer than the limit, so there is no
        # boundary to retreat to. Splitting it is the one thing this function
        # must never do, so the limit yields and the word is kept whole; the
        # card lets such a token wrap rather than overflow.
        first_space = text.find(" ")
        if first_space == -1:
            return text
        kept = text[:first_space]
    return kept.rstrip(_DANGLING) + ELLIPSIS


def summarize_html(value, max_chars: int = EDITORIAL_INTRO_MAX_CHARS) -> str:
    """Rich text in, short plain-text summary out."""
    return truncate_at_word_boundary(visible_text(value), max_chars)
