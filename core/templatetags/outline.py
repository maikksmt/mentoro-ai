from django import template

from core.richtext.outline import build_outline

register = template.Library()


@register.simple_tag
def outline(body, sections=(), before=None, after=None):
    """
    ``{% outline display_body display_sections before=display_intro as text %}``

    ``before`` and ``after`` name the other texts on the page, so that no
    anchor repeats one of their ids.
    """
    return build_outline(body, sections, before=before, after=after)
