from django import template
from django.utils.safestring import mark_safe

from core.richtext.links import is_external

register = template.Library()


@register.simple_tag
def new_tab(url) -> str:
    """``<a href="{{ url }}"{% new_tab url %}>``, where ``url`` may lead to
    MentoroAI or to another website. A new tab is for the latter only."""
    return mark_safe(' target="_blank" rel="noopener"') if is_external(str(url or "")) else ""  # nosec B308 B703  # fixed text
