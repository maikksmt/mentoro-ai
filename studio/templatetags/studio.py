from __future__ import annotations

from django import forms, template
from django.utils.translation import gettext as _

from core.richtext.blueprints import blueprint_html as render_blueprint
from core.richtext.blueprints import placeholder_texts as all_placeholder_texts
from core.richtext.links import render_page_content
from studio.forms.fields import SplitChoices
from studio.state import STATUS_LABELS, STATUS_TONES, language_name

register = template.Library()


@register.filter
def status_label(status: str):
    return STATUS_LABELS.get(status, status)


@register.filter
def status_tone(status: str) -> str:
    return STATUS_TONES.get(status, "badge-ghost")


@register.filter
def language_label(code: str):
    return language_name(code)


@register.filter
def language_labels(codes) -> str:
    return ", ".join(str(language_name(code)) for code in codes)


@register.filter
def public_html(value):
    """Stored rich text through the public page's own renderer."""
    return render_page_content(value)


@register.filter
def blueprint_html(blueprint, language: str):
    return render_blueprint(blueprint.key, language)


@register.simple_tag
def placeholder_texts() -> list[str]:
    return sorted(all_placeholder_texts())


@register.filter
def person(user) -> str:
    """Display name without ever exposing an e-mail address."""
    if user is None:
        return _("nobody")
    name = user.get_full_name() or user.get_username()
    return name.partition("@")[0]


@register.inclusion_tag("studio/partials/field.html")
def studio_field(field, *, hide_label: bool = False, large: bool = False):
    """Label, control, help and errors of one form field, connected for
    assistive technology."""
    widget = field.field.widget
    described = []
    if field.errors:
        described.append(f"{field.auto_id}_error")
    if field.help_text:
        described.append(f"{field.auto_id}_help")
    attrs = {}
    if described:
        attrs["aria-describedby"] = " ".join(described)
    if field.errors:
        attrs["aria-invalid"] = "true"
        attrs["class"] = f"{widget.attrs.get('class', '')} studio-invalid"
    if large:
        # Long titles wrap instead of scrolling out of sight; still one line of text.
        widget = field.field.widget = forms.Textarea(widget.attrs)
        attrs["class"] = f"{attrs.get('class', widget.attrs.get('class', ''))} studio-title-input"
        attrs["rows"] = 1
        attrs["data-single-line"] = ""
    return {
        "field": field,
        "control": field.as_widget(attrs=attrs),
        "is_toggle": isinstance(widget, forms.CheckboxInput),
        "is_group": isinstance(widget, SplitChoices),
        "hide_label": hide_label,
    }


@register.simple_tag(takes_context=True)
def query_with(context, **changes) -> str:
    """The list's current query string with some values replaced; an empty
    value drops the parameter. Always starts a changed filter on page 1."""
    params = dict(context.get("filters").params) if context.get("filters") else {}
    params.update(changes)
    data = context["request"].GET.__class__(mutable=True)
    for name, value in params.items():
        if value not in ("", None):
            data[name] = str(value)
    return f"?{data.urlencode()}"
