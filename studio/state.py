"""What an author needs to know about a piece of content at a glance: its
languages, whether it is online, and whether the draft is ahead of it."""
from __future__ import annotations

from dataclasses import dataclass

from django.conf import settings
from django.utils.translation import get_language
from django.utils.translation import gettext_lazy as _

from core.text import visible_text

CONTENT_LANGUAGES: tuple[str, ...] = tuple(code for code, _label in settings.LANGUAGES)
LANGUAGE_NAMES = {"de": _("German"), "en": _("English")}

STATUS_LABELS = {
    "draft": _("Draft"),
    "review": _("In review"),
    "rework": _("Needs rework"),
    "approved": _("Approved"),
    "published": _("Published"),
    "archived": _("Archived"),
}
#: DaisyUI badge modifier per status
STATUS_TONES = {
    "draft": "badge-ghost",
    "review": "badge-info",
    "rework": "badge-warning",
    "approved": "badge-accent",
    "published": "badge-success",
    "archived": "badge-ghost",
}


def language_name(code: str):
    return LANGUAGE_NAMES.get(code, code.upper())


@dataclass(frozen=True)
class LanguageState:
    code: str
    exists: bool
    #: has title and any text beyond it
    complete: bool
    #: visitors can read this language right now
    public: bool

    @property
    def name(self):
        return language_name(self.code)

    @property
    def summary(self):
        """Tooltip and screen reader text."""
        if not self.exists:
            return _("online, missing in the draft") if self.public else _("missing")
        if not self.complete:
            return _("incomplete, online") if self.public else _("incomplete")
        return _("online") if self.public else _("saved, not online")


def preferred_language(codes, wanted: str | None = None) -> str:
    """The requested language if there is a text in it, else the interface
    language, else any. ``""`` if there is no text at all."""
    for code in (wanted, get_language()):
        if code in codes:
            return code
    return min(codes, default="")


def language_states(obj, *, is_public: bool) -> list[LanguageState]:
    """Reads stored translation rows only, so a fallback language can never
    make a missing version look finished."""
    rows = {row.language_code: row for row in obj.translations.all()}
    snapshot = obj.live_i18n or {}
    return [
        LanguageState(
            code=code,
            exists=code in rows,
            complete=code in rows and _is_complete(rows[code], obj),
            public=is_public and (code in snapshot if snapshot else code in rows),
        )
        for code in CONTENT_LANGUAGES
    ]


def _is_complete(row, obj) -> bool:
    if not (row.title.strip() and row.slug):
        return False
    if hasattr(row, "persona") and not row.persona.strip():
        return False
    if any(visible_text(getattr(row, name, "") or "") for name in ("body", "intro")):
        return True
    # A guide may consist of sections alone.
    return hasattr(obj, "sections") and obj.sections.filter(
        translations__language_code=row.language_code
    ).exists()


def best_title(obj) -> tuple[str, str]:
    """``(title, language)`` in the interface language if stored, else in any
    other - labelled, so nobody mistakes it for a translation."""
    rows = {row.language_code: row for row in obj.translations.all()}
    order = [get_language(), *CONTENT_LANGUAGES, *rows]
    for code in order:
        if code in rows and rows[code].title.strip():
            return rows[code].title, code
    return "", ""


def public_ids(model, pks) -> set[int]:
    """Which of ``pks`` have a public page - the site's own rule, unmodified."""
    return set(model._default_manager.visible_on_site().filter(pk__in=pks).values_list("pk", flat=True))
