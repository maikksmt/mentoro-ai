from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from django import template
from django.conf import settings
from django.templatetags.static import static
from django.utils.html import format_html, json_script
from django.utils.safestring import mark_safe

register = template.Library()

#: Below ``static/``
MODULE_FOLDER = "js/prompt-studio"


@lru_cache(maxsize=1)
def _modules() -> tuple[str, ...]:
    root = Path(settings.BASE_DIR) / "static"
    return tuple(sorted(path.relative_to(root).as_posix() for path in (root / MODULE_FOLDER).rglob("*.js")))


@register.simple_tag
def prompt_studio_modules(nonce: str = ""):
    """
    The import map of the editor.

    Modules import each other by their plain names; in production files are
    served under names with a content hash. The map connects the two, so a new
    release never mixes old and new modules from the browser's cache.
    """
    imports = {f"{settings.STATIC_URL}{name}": static(name) for name in _modules()}
    # json_script escapes the content; only the type of the element changes.
    markup = json_script({"imports": imports}).replace(
        'type="application/json"', format_html('type="importmap" nonce="{}"', nonce), 1,
    )
    return mark_safe(markup)  # nosec B308 B703
