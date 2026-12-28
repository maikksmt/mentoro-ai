"""
What a term leads to: other terms, and content of the website.

Every suggestion has a reason a reader can check. A term is related if one
explanation uses the name of the other, a page if its title names the term or
its text links to it, a chapter of the history of AI if its authors assigned
the term to it. Where there is no such reason nothing is suggested; the same
topic alone is none.
"""
from __future__ import annotations

import re

from django.db.models import Count, Q, TextField
from django.db.models.functions import Cast
from django.urls import reverse
from django.utils.translation import override

from content.ai_history.chapters import CHAPTERS
from core.connections import MODELS, Connections
from core.projections import public_content_value_expression
from core.services import to_teaser_item
from core.text import visible_text
from glossary.models import GlossaryTerm
from glossary.names import names_of, sort_key, topic_key
from guides.models import Guide, GuideTranslation
from prompts.models import Prompt, PromptTranslation
from usecases.models import UseCase, UseCaseTranslation

MAX_TERMS = 6
MAX_PAGES = 3
#: How many explanations are read to find the last of them.
MAX_CANDIDATES = 20
#: A name used by more than this share of all explanations is an everyday word
#: there ("model", "data"), not a reference to the term.
EVERYDAY_SHARE = 0.1
#: A few mentions are no everyday word, however small the glossary is.
EVERYDAY_MINIMUM = 5

#: Endings a name can have in a sentence: "Transformern", "embeddings".
_ENDINGS = "(?:s|es|e|n|en)?"


def _patterns(term: str) -> tuple[list[str], list[str]]:
    """Regular expressions for Python and PostgreSQL: any case, and as written.
    Short names and abbreviations are only themselves in capitals."""
    loose, strict = [], []
    for name in names_of(term):
        if "(" in name or len(name) < 2:
            # Nobody writes "Token (NLP)" in a sentence.
            continue
        words = r"[ -]".join(re.escape(word) for word in re.split(r"[\s-]+", name) if word)
        if len(name) <= 4 or name.isupper():
            strict.append(words)
        else:
            loose.append(words + _ENDINGS)
    return loose, strict


def _whole_word(alternatives: list[str]) -> str:
    return rf"(?<![\w-])(?:{'|'.join(alternatives)})(?![\w-])"


def _mentions(text: str, term: str) -> bool:
    loose, strict = _patterns(term)
    return bool(
        (loose and re.search(_whole_word(loose), text, re.IGNORECASE))
        or (strict and re.search(_whole_word(strict), text))
    )


def _explanations_using(term: str) -> Q:
    loose, strict = _patterns(term)
    condition = Q(pk__in=())
    for field in ("short_definition", "long_definition"):
        if loose:
            condition |= Q(**{f"{field}__iregex": _whole_word(loose)})
        if strict:
            condition |= Q(**{f"{field}__regex": _whole_word(strict)})
    return condition


def related_terms(term: GlossaryTerm) -> list[GlossaryTerm]:
    """
    Terms this explanation uses, the most specific first, then terms whose
    explanation uses this one, those on the same topic first.
    """
    others = GlossaryTerm.objects.filter(language=term.language).exclude(pk=term.pk).order_by()
    text = visible_text(f"{term.short_definition} {term.long_definition}")
    folded = text.casefold()
    used = [
        (pk, name) for pk, name in others.values_list("pk", "term")
        # Cheap and rules out nearly all of them.
        if any(re.split(r"[\s-]", part, maxsplit=1)[0].casefold() in folded for part in names_of(name))
        and _mentions(text, name)
    ]

    counts = GlossaryTerm.objects.filter(language=term.language).aggregate(
        total=Count("pk"), **{f"n{pk}": Count("pk", filter=_explanations_using(name)) for pk, name in used}
    )
    everyday = max(EVERYDAY_MINIMUM, counts["total"] * EVERYDAY_SHARE)
    chosen = sorted((counts[f"n{pk}"], sort_key(name), pk) for pk, name in used if counts[f"n{pk}"] <= everyday)
    pks = [pk for _count, _name, pk in chosen][:MAX_TERMS]

    if len(pks) < MAX_TERMS:
        topic = topic_key(term.category)
        using = sorted(
            others.filter(_explanations_using(term.term)).exclude(pk__in=pks).values_list("pk", "term", "category"),
            key=lambda row: (not topic or topic_key(row[2]) != topic, sort_key(row[1])),
        )[:MAX_CANDIDATES]
        # The database also looks into the addresses of links.
        texts = GlossaryTerm.objects.in_bulk([pk for pk, _name, _category in using])
        pks += [
            pk for pk, _name, _category in using
            if _mentions(visible_text(f"{texts[pk].short_definition} {texts[pk].long_definition}"), term.term)
        ][: MAX_TERMS - len(pks)]
    found = GlossaryTerm.objects.only("term", "slug", "short_definition").in_bulk(pks)
    return [found[pk] for pk in pks if pk in found]


_PAGES = (
    ("guide", Guide, GuideTranslation),
    ("prompt", Prompt, PromptTranslation),
    ("usecase", UseCase, UseCaseTranslation),
)


def pages_about(term: GlossaryTerm) -> list[dict]:
    """Published guides, prompts and use cases that name the term in their
    title, then those whose text leads to its explanation."""
    keys = []
    for kind, model, translations in _PAGES:
        title = public_content_value_expression(translations, "title", language_code=term.language)
        visible = model.objects.visible_in_language(term.language)
        titles = visible.annotate(public_title=Cast(title, TextField())).order_by("-published_at", "-pk")
        keys += [(kind, pk) for pk, name in titles.values_list("pk", "public_title") if _mentions(name or "", term.term)]
    connections = Connections.load(term.language)
    keys += [
        key for key in connections.leading_to(("term", term.slug), MODELS, limit=len(keys) + MAX_PAGES)
        if key not in keys
    ]
    return [
        {**to_teaser_item(page, kind, term.language), "kind": kind}
        for page, kind in connections.objects(keys[:MAX_PAGES])
    ]


def history_chapters(term: GlossaryTerm) -> list[dict]:
    """Chapters of the history of AI that point to this term."""
    column = 0 if term.language == "de" else 1
    with override(term.language):
        page = reverse("content:ai-history")
        return [
            {"title": str(chapter.title), "period": str(chapter.period), "url": f"{page}#{chapter.id}"}
            for chapter in CHAPTERS
            if any(pair[column] == term.slug for pair in chapter.glossary)
        ]
