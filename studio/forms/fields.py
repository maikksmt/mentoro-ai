"""Shared form building blocks: consistent widgets, rich text and web addresses."""
from __future__ import annotations

from collections import Counter

from django import forms
from django.template.loader import render_to_string
from django.utils.safestring import mark_safe
from django.utils.text import slugify
from django.utils.translation import ngettext

from core.richtext.blueprints import count_placeholders, undescribed_images
from core.text import visible_text


class RichTextWidget(forms.Textarea):
    """A text area ``static/js/studio-editor.js`` turns into TinyMCE.

    ``blueprints=False`` is for fields whose layout never reaches visitors
    because only their plain text is shown."""

    def __init__(self, *, size: str = "full", blueprints: bool = True):
        attrs = {"data-richtext": size, "rows": 6 if size == "compact" else 14}
        if blueprints:
            attrs["data-blueprints"] = ""
        super().__init__(attrs=attrs)


class SplitChoices(forms.CheckboxSelectMultiple):
    """Multiple choice as a filterable check list instead of a Ctrl-click box."""

    template_name = "studio/widgets/check_list.html"

    def _render(self, template_name, context, renderer=None):
        # Django's default form renderer only knows its own templates. The
        # project's loader is used here instead of changing the renderer for
        # every form on the site.
        return mark_safe(render_to_string(template_name, context))  # nosec B308 B703  # an autoescaped template


def style_fields(form: forms.BaseForm) -> None:
    """Apply the design system to every widget. Errors and help text are
    connected to it when the field is rendered, see ``studio_field``."""
    for field in form.fields.values():
        widget = field.widget
        if isinstance(widget, SplitChoices) or widget.is_hidden:
            continue
        if isinstance(widget, forms.CheckboxInput):
            css = "toggle toggle-primary"
        elif isinstance(widget, forms.Textarea):
            css = "textarea w-full"
        elif isinstance(widget, forms.ClearableFileInput):
            css = "file-input w-full"
        elif isinstance(widget, forms.Select):
            css = "select w-full"
        else:
            css = "input w-full"
        widget.attrs["class"] = f"{css} {widget.attrs.get('class', '')}".strip()


def free_slug(model, text: str, *, exclude_pk=None, fields=("slug",), fallback: str) -> str:
    """A web address from ``text`` that nothing in ``fields`` uses yet."""
    base = slugify(text)[:200] or fallback
    others = model.objects.exclude(pk=exclude_pk)
    slug, number = base, 2
    while any(others.filter(**{name: slug}).exists() for name in fields):
        slug = f"{base}-{number}"
        number += 1
    return slug


def clean_richtext(value: str) -> str:
    """An editor that was opened and left empty submits markup without
    content; store that as empty. Images and embeds count as content."""
    value = value or ""
    if any(tag in value.lower() for tag in ("<img", "<table", "<hr", "<iframe", "<video")):
        return value
    return value if visible_text(value).strip() else ""


def clean_public_richtext(value: str, before: str = "") -> str:
    """For texts that are online as soon as they are saved: there is no review
    to catch a forgotten example text or image description. Images that had no
    description in the text ``before`` do not stand in the way of a change."""
    value = clean_richtext(value)
    if count := count_placeholders(value):
        raise forms.ValidationError(ngettext(
            "%(count)d example from a blueprint is still in the text. Please replace or remove it.",
            "%(count)d examples from a blueprint are still in the text. Please replace or remove them.",
            count,
        ) % {"count": count})
    if count := (Counter(undescribed_images(value)) - Counter(undescribed_images(before))).total():
        raise forms.ValidationError(ngettext(
            "%(count)d image has no description. Please describe what it shows, or mark it as decorative.",
            "%(count)d images have no description. Please describe what they show, or mark them as decorative.",
            count,
        ) % {"count": count})
    return value
