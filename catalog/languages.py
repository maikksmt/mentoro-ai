"""The languages a tool can be used in, as stored in ``Tool.language_support``."""
from __future__ import annotations

from django.utils.translation import get_language
from django.utils.translation import gettext_lazy as _

NAMES = {
    "de": _("German"),
    "en": _("English"),
    "fr": _("French"),
    "es": _("Spanish"),
    "it": _("Italian"),
    "pt": _("Portuguese"),
    "nl": _("Dutch"),
    "ja": _("Japanese"),
    "ko": _("Korean"),
    "hi": _("Hindi"),
    "ar": _("Arabian"),
    "tr": _("Turkish"),
    "pl": _("Polish"),
    "ru": _("Russian"),
    "zh": _("Chinese"),
    "sv": _("Swedish"),
    "da": _("Danish"),
    "fi": _("Finnish"),
    "no": _("Norwegian"),
    "cs": _("Czech"),
}
#: Stands for languages that are not listed one by one.
MORE = "+"

#: Country codes that are often taken for the code of the language.
_MISTAKEN = {"jp": "ja", "cn": "zh", "kr": "ko", "cz": "cs", "dk": "da", "se": "sv", "gb": "en", "us": "en", "br": "pt"}


class UnknownLanguageCode(ValueError):
    pass


def normalized(entries: list[str]) -> list[str]:
    """Codes in one spelling and each once, "more" last. A language without a
    code here keeps its full name."""
    found: dict[str, None] = {}
    more = False
    for entry in entries:
        code = entry.strip()
        if len(code) == 2:
            code = _MISTAKEN.get(code.lower(), code.lower())
            if code not in NAMES:
                raise UnknownLanguageCode(entry.strip())
        if code == MORE:
            more = True
        elif code:
            found[code] = None
    return [*found, *([MORE] if more else [])]


def names(codes: list[str]) -> list[str]:
    """Names for readers, the language they are reading in first."""
    own = (get_language() or "")[:2]
    ordered = sorted(codes or [], key=lambda code: (code == MORE, code != own))
    return [str(_("More")) if code == MORE else str(NAMES.get(code, code)) for code in ordered]
