"""
Terms explained where they are linked.

``{% explain_terms %}…{% endexplain_terms %}`` looks for links to the glossary in
what it encloses and adds their short definitions as data. static/js/site.js shows them
beside the link; without it the links lead to the glossary as ever. The text
itself is not touched, and nobody writes a definition twice.
"""
from __future__ import annotations

import re

from django import template
from django.conf import settings
from django.db.models import Q
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.safestring import mark_safe
from django.utils.translation import get_language, override

from core.text import summarize_html, visible_text
from glossary.models import GlossaryTerm

register = template.Library()

#: A definition is two or three sentences. A longer one ends here and goes on
#: on its own page.
MAX_CHARS = 480

_LINK = re.compile(
    rf'<a\s[^>]*?\bhref="(?:{re.escape(settings.SITE_URL.rstrip("/"))})?'
    rf'(?P<path>/(?P<language>{"|".join(code for code, _name in settings.LANGUAGES)})/glossary/(?P<slug>[\w-]+)/)["?#]'
)


def explained_terms(html: str) -> dict[str, dict[str, str]]:
    """Address as linked -> the term in the language of the page.

    A link into the other language is explained in the one being read, if the
    term exists there. A term that is gone has no entry.
    """
    links = {match["path"]: (match["language"], match["slug"]) for match in _LINK.finditer(html)}
    if not links:
        return {}
    language = get_language()
    wanted = Q()
    for code in {code for code, _slug in links.values()}:
        wanted |= Q(language=code, slug__in=[slug for other, slug in links.values() if other == code])
    found = {(term.language, term.slug): term for term in GlossaryTerm.objects.filter(wanted)}
    foreign = {term.translation_group for (code, _slug), term in found.items() if code != language}
    own = {
        term.translation_group: term
        for term in (GlossaryTerm.objects.filter(language=language, translation_group__in=foreign) if foreign else ())
    }
    terms = {}
    for path, key in links.items():
        if key not in found:
            continue
        term = own.get(found[key].translation_group, found[key])
        definition = summarize_html(term.short_definition, MAX_CHARS)
        if not definition:
            continue
        with override(term.language):
            url = reverse("glossary:detail", args=[term.slug])
        terms[path] = {"term": visible_text(term.term), "text": definition, "url": url, "lang": term.language}
    return terms


class ExplainTermsNode(template.Node):
    def __init__(self, nodelist):
        self.nodelist = nodelist

    def render(self, context):
        html = self.nodelist.render(context)
        terms = explained_terms(html)
        if not terms:
            return html
        # The enclosed part comes out of the template engine as it is, escaped there.
        return mark_safe(html + render_to_string("glossary/_explained_terms.html", {"terms": terms}))  # nosec B308 B703


@register.tag
def explain_terms(parser, token):
    nodelist = parser.parse(("endexplain_terms",))
    parser.delete_first_token()
    return ExplainTermsNode(nodelist)
