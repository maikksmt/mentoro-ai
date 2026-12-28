import json

from django import template
from django.utils.safestring import mark_safe

register = template.Library()

#: As Django's ``json_script`` does it: no text can end the script element.
_ESCAPES = {ord(">"): "\\u003E", ord("<"): "\\u003C", ord("&"): "\\u0026"}


@register.filter
def jsonld(value):
    """A dictionary as JSON-LD, safe inside a script element."""
    try:
        text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    except Exception:  # noqa: BLE001 - template filter must never break rendering
        return "{}"
    return mark_safe(text.translate(_ESCAPES))  # nosec
