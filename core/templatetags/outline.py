from django import template

from core.richtext.outline import build_outline

register = template.Library()


@register.simple_tag
def outline(body, sections=()):
    """``{% outline display_body display_sections as text %}``"""
    return build_outline(body, sections)
