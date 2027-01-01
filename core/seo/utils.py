# core/seo/utils.py
# GPL-3.0-or-later, with additional terms under its section 7 (c) and (e): docs/BRAND_ASSETS_LICENSE.md
from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist
from django.templatetags.static import static
from django.urls import NoReverseMatch, reverse
from django.utils.translation import get_language, override

from core.text import truncate_at_word_boundary, visible_text

from .types import AltHref


def absolute_url(path_or_url: str) -> str:
    if path_or_url.startswith("http"):
        return path_or_url
    base = getattr(settings, "SITE_URL", "").rstrip("/")
    return f"{base}/{path_or_url.lstrip('/')}"


def localized_alternates(
        request,
        url_name: str | None = None,
        kwargs: dict | None = None,
        obj: object | None = None,
) -> list[dict]:
    """
    Erzeugt hreflang-Alternates - nur für Sprachen, in denen das Ziel
    tatsächlich öffentlich erreichbar ist.

    - Wenn `obj` ein TranslatableModel mit `get_absolute_url(language=...)` ist,
      werden pro Sprache die sprachspezifischen URLs benutzt. Fehlt eine
      Übersetzung für eine Sprache, wird diese Sprache übersprungen - es wird
      nicht auf `reverse(url_name, ...)` zurückgefallen, da das ohne den zum
      Objekt gehörigen Slug ohnehin keine gültige URL ergäbe.
    - Nur wenn kein `obj` übergeben wurde, wird `reverse(url_name, kwargs=...)`
      pro Sprache verwendet (Listen-/Index-Seiten ohne Objektbezug).
    """
    alts: list[AltHref] = []
    obj_aware = obj is not None and hasattr(obj, "get_absolute_url")

    for code, lang_name in settings.LANGUAGES:
        url: str | None = None

        if obj_aware:
            published = getattr(obj, "live_i18n", None)
            has_translation = getattr(obj, "has_translation", None)
            if published:
                # The published languages count, not those of the draft.
                if code not in published:
                    continue
            elif callable(has_translation) and not has_translation(code):
                continue
            with override(code):
                try:
                    url = obj.get_absolute_url(language=code)
                except TypeError:
                    url = obj.get_absolute_url()  # type: ignore[call-arg]
                except (ObjectDoesNotExist, NoReverseMatch):
                    continue
        elif url_name is not None:
            with override(code):
                url = reverse(url_name, kwargs=kwargs or {})

        if not url or url == "#":
            continue

        alts.append(AltHref(lang=code, url=absolute_url(url)))

    default_lang = getattr(settings, "LANGUAGE_CODE", None)
    xdefault_alt = next((a for a in alts if a.lang == default_lang), None)
    if xdefault_alt:
        alts.append(AltHref(lang="x-default", url=xdefault_alt.url))
    else:
        # absolute Notfall-Variante
        alts.append(AltHref(lang="x-default", url=absolute_url(request.path)))

    return alts


#: About as much as search engines show. Not a rule for authors.
DESCRIPTION_LENGTH = 155


def seo_description(*texts: str) -> str:
    """One description from rich texts, the most important first; whole words only."""
    joined = " ".join(filter(None, (visible_text(text) for text in texts)))
    return truncate_at_word_boundary(joined, DESCRIPTION_LENGTH)


def get_og_image(og_img: str | None = None) -> str:
    """
    Liefert eine absolute URL für og:image.
    - Wenn og_img übergeben wird: diese verwenden.
    - Sonst: das Standardbild in der Sprache der Seite.
    """
    if og_img:
        return absolute_url(og_img)

    language = "de" if (get_language() or "").startswith("de") else "en"
    return absolute_url(static(f"img/og-{language}.png"))
