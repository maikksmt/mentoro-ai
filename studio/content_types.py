"""The four editorial content types, described once for every Studio view."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from django.http import Http404
from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _

from compare.models import Comparison
from compare.preview import build_comparison_draft_preview_context
from guides.models import Guide
from guides.presentation import build_draft_guide_context
from prompts.models import Prompt
from prompts.presentation import build_draft_prompt_context
from usecases.models import UseCase
from usecases.presentation import build_draft_usecase_context


@dataclass(frozen=True)
class ContentType:
    #: URL segment and CSS/test hook
    key: str
    model: type
    label: str | Promise
    label_plural: str | Promise
    new_label: str | Promise
    #: one line for the "what do you want to write?" choice
    description: str | Promise
    icon: str
    preview_template: str
    preview_context: Callable[[object, str], dict]


CONTENT_TYPES: tuple[ContentType, ...] = (
    ContentType(
        key="guides",
        model=Guide,
        label=_("Guide"),
        label_plural=_("Guides"),
        new_label=_("New guide"),
        description=_("Explain a topic step by step, with sections and links to related content."),
        icon="book-open",
        preview_template="guides/guide_detail.html",
        preview_context=build_draft_guide_context,
    ),
    ContentType(
        key="prompts",
        model=Prompt,
        label=_("Prompt"),
        label_plural=_("Prompts"),
        new_label=_("New prompt"),
        description=_("Share a prompt readers can copy, with a short introduction and tips."),
        icon="chat-bubble-left-right",
        preview_template="prompts/prompt_detail.html",
        preview_context=build_draft_prompt_context,
    ),
    ContentType(
        key="usecases",
        model=UseCase,
        label=_("Use case"),
        label_plural=_("Use cases"),
        new_label=_("New use case"),
        description=_("Show how a specific audience solves a real task with AI tools."),
        icon="light-bulb",
        preview_template="usecases/detail.html",
        preview_context=build_draft_usecase_context,
    ),
    ContentType(
        key="comparisons",
        model=Comparison,
        label=_("Comparison"),
        label_plural=_("Comparisons"),
        new_label=_("New comparison"),
        description=_("Compare AI tools side by side, with strengths and weaknesses."),
        icon="scale",
        preview_template="compare/comparison_detail.html",
        preview_context=build_comparison_draft_preview_context,
    ),
)

_BY_KEY = {spec.key: spec for spec in CONTENT_TYPES}
_BY_MODEL = {spec.model: spec for spec in CONTENT_TYPES}


def get_content_type(key: str) -> ContentType:
    try:
        return _BY_KEY[key]
    except KeyError:
        raise Http404(f"unknown content type {key!r}") from None


def content_type_for(obj_or_model) -> ContentType:
    return _BY_MODEL[obj_or_model._meta.concrete_model]
