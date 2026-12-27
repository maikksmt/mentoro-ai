"""
The editor's form: one content object, one content language, one submit.

:class:`ContentEditor` bundles the shared settings, the text in the edited
language and - for guides and comparisons - the nested sections, links and
tools. It validates and saves them as a unit; permission, locking, conflict
detection and revisions are the job of ``core.editorial_content``.

Nested rows are addressed by *key*: the row's id, or ``new-…`` for a row added
in the browser. Their order in the submitted form is their order in the
content, so there is no position field to manipulate or to keep in sync. A key
that is not one of the object's own rows is refused.

Text is edited on the translation rows themselves, one language at a time.
Parler's fallback never gets a say here: a missing language is an empty form.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from django import forms
from django.contrib.contenttypes.models import ContentType as DjangoContentType
from django.core.exceptions import BadRequest
from django.core.validators import URLValidator
from django.utils.translation import gettext_lazy as _

from catalog.models import Category, Tool
from compare.models import Comparison, ComparisonToolEntry
from core.editorial_revisions import free_positions
from core.projections import public_content_value
from guides.models import Guide, GuideItem, GuideSection
from prompts.models import Prompt
from studio.forms.fields import (
    RichTextWidget,
    SplitChoices,
    clean_richtext,
    free_slug,
    style_fields,
)
from usecases.models import UseCase

LABELS = {
    "title": _("Title"),
    "slug": _("Web address"),
    "persona": _("Audience"),
    "intro": _("Introduction"),
    "body": _("Main text"),
    "outro": _("Closing"),
    "teaser": _("Short text"),
    "label": _("Heading"),
    "summary": _("Summary"),
    "pros": _("Strengths"),
    "cons": _("Weaknesses"),
    "special": _("Special features"),
}
HELP = {
    "title": _("Say what readers will get. This is the headline and the search result title."),
    "slug": _("Last part of the page's address. Leave empty to derive it from the title."),
    "persona": _("Who is this for? For example: marketing teams, teachers, freelancers."),
    "intro": _("Two or three sentences shown in lists and above the text."),
    "label": _("Optional. Without it, the tool's name is used."),
    "summary": _("What this tool is about in the context of this comparison."),
}
PROMPT_LABELS = {"body": _("Prompt text"), "outro": _("Tips and variations")}
PROMPT_HELP = {
    "body": _("The prompt itself, exactly as readers should copy it."),
    "outro": _("Optional: how to adapt the prompt, or what to watch out for."),
}
COMPACT = {"intro", "teaser", "pros", "cons", "special", "summary"}
#: Shown to visitors as plain text, or copied by them: a layout would be lost
#: or in the way.
WITHOUT_BLUEPRINTS = {(GuideItem, "teaser"), (Prompt, "body")}
RICH = {"intro", "body", "outro", "teaser", "summary", "pros", "cons", "special"}

_KEY = re.compile(r"\A(?:[1-9][0-9]{0,9}|new-[a-z0-9]{1,16})\Z")
_MAX_ROWS = 200


class TextForm(forms.ModelForm):
    """Text of one translation row. Subclasses come from :func:`text_form`."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        style_fields(self)

    def clean(self):
        cleaned = super().clean()
        for name in RICH & cleaned.keys():
            cleaned[name] = clean_richtext(cleaned[name])
        return cleaned

    def clean_title(self):
        # The field wraps long titles, so a pasted line break is possible.
        return " ".join(self.cleaned_data["title"].split())


class RootTextForm(TextForm):
    """Adds the web address, which only whole pages have."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["slug"].required = False

    def clean_slug(self):
        slug = self.cleaned_data["slug"]
        model = self._meta.model
        if not slug:
            # An existing address never changes just because the field was
            # emptied: published links depend on it.
            return self.instance.slug or free_slug(
                model, self.cleaned_data.get("title", ""),
                exclude_pk=self.instance.pk, fields=("slug", "public_slug"), fallback="content",
            )
        taken = model.objects.exclude(pk=self.instance.pk)
        if taken.filter(slug=slug).exists() or taken.filter(public_slug=slug).exists():
            raise forms.ValidationError(_("This address is already in use. Please choose another one."))
        return slug


def text_form(model, names, *, base=TextForm, labels=None, help_texts=None):
    """A form class for the translated fields ``names`` of ``model``."""
    return forms.modelform_factory(
        model._parler_meta.root_model,
        form=base,
        fields=names,
        labels={name: {**LABELS, **(labels or {})}[name] for name in names},
        help_texts={name: {**HELP, **(help_texts or {})}.get(name, "") for name in names},
        widgets={
            name: RichTextWidget(
                size="compact" if name in COMPACT else "full",
                blueprints=(model, name) not in WITHOUT_BLUEPRINTS,
            )
            for name in names
            if name in RICH
        },
    )


# --- shared settings -----------------------------------------------------------


class SettingsForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, model in (("tools", Tool), ("categories", Category)):
            if name in self.fields:
                self.fields[name].queryset = (
                    model.objects.order_by("pk").prefetch_related("translations").distinct()
                )
        style_fields(self)


_SETTINGS_WIDGETS = {"tools": SplitChoices(), "categories": SplitChoices()}
_SETTINGS_LABELS = {
    "tools": _("AI tools"),
    "categories": _("Categories"),
    "tags": _("Tags"),
    "is_starter": _("Starter guide"),
}


def settings_form(model, names, help_texts):
    return forms.modelform_factory(
        model,
        form=SettingsForm,
        fields=names,
        labels={name: _SETTINGS_LABELS[name] for name in names},
        help_texts=help_texts,
        widgets={name: widget for name, widget in _SETTINGS_WIDGETS.items() if name in names},
    )


@dataclass(frozen=True)
class EditorSpec:
    settings: type
    text: type
    #: fields of ``text`` in the main column, in writing order
    writing: tuple[str, ...]


EDITORS = {
    Guide: EditorSpec(
        settings=settings_form(
            Guide,
            ("categories", "tools", "is_starter"),
            {
                "categories": _("Helps readers find the guide."),
                "tools": _("AI tools the guide deals with."),
                "is_starter": _("Shown first in the guide list and linked on the homepage. Only one published guide can be the starter guide."),
            },
        ),
        text=text_form(Guide, ("title", "slug", "intro", "body"), base=RootTextForm),
        writing=("intro", "body"),
    ),
    Prompt: EditorSpec(
        settings=settings_form(
            Prompt,
            ("tools", "tags"),
            {
                "tools": _("AI tools this prompt was written for."),
                "tags": _("Keywords, separated by commas."),
            },
        ),
        text=text_form(
            Prompt, ("title", "slug", "intro", "body", "outro"),
            base=RootTextForm, labels=PROMPT_LABELS, help_texts=PROMPT_HELP,
        ),
        writing=("intro", "body", "outro"),
    ),
    UseCase: EditorSpec(
        settings=settings_form(UseCase, ("tools",), {"tools": _("AI tools used in this use case.")}),
        text=text_form(
            UseCase, ("title", "slug", "persona", "intro", "body", "outro"), base=RootTextForm
        ),
        writing=("persona", "intro", "body", "outro"),
    ),
    Comparison: EditorSpec(
        settings=settings_form(Comparison, (), {}),
        text=text_form(Comparison, ("title", "slug", "intro", "body"), base=RootTextForm),
        writing=("intro", "body"),
    ),
}

SectionForm = text_form(
    GuideSection, ("title", "body"), help_texts={"title": _("Headline of this section.")},
    labels={"body": _("Text")},
)

_ItemTextForm = text_form(
    GuideItem, ("title", "teaser"), labels={"title": _("Link text")},
    help_texts={"title": _("Taken from the linked page if you leave it empty.")},
)

#: link kind -> model, exactly the targets ``GuideItem`` allows
LINK_MODELS = {
    "guide": Guide,
    "prompt": Prompt,
    "usecase": UseCase,
    "tool": Tool,
    "comparison": Comparison,
}


def link_title(kind: str, obj, language: str) -> str:
    """The name visitors know. A linked page's draft title stays private, even
    to the author of the guide that links to it."""
    if kind == "tool":
        return str(obj)
    return public_content_value(obj, "title", language_code=language)


def public_link_targets(kind: str, language: str):
    """What a guide may link to: only pages a visitor can open."""
    model = LINK_MODELS[kind]
    if model is Tool:
        return Tool.objects.public()
    return model.objects.visible_in_language(language)


class ItemForm(_ItemTextForm):
    """A link inside a section: to our own content or to another website."""

    target = forms.CharField(required=False, widget=forms.HiddenInput)
    url = forms.URLField(
        required=False, label=_("Address of another website"), assume_scheme="https",
        validators=[URLValidator(schemes=["http", "https"])],
    )
    is_published = forms.BooleanField(required=False, label=_("Show on the page"))

    def __init__(self, *args, item: GuideItem, language: str, **kwargs):
        self.item = item
        self.language = language
        initial = {
            "target": f"{item.kind}:{item.object_id}" if item.object_id else "",
            "url": item.url,
            "is_published": item.is_published,
            **kwargs.pop("initial", {}),
        }
        super().__init__(*args, initial=initial, **kwargs)
        self.fields["title"].required = False

    @property
    def target_label(self) -> str:
        """Name of the currently chosen page, for display next to the picker."""
        kind, pk = self._split(self["target"].value() or "")
        if kind is None:
            return ""
        # A saved link keeps its name when the page goes offline. Any other id
        # is just input: naming it would tell drafts of other people apart.
        saved = (self.item.kind, self.item.object_id) == (kind, pk)
        candidates = LINK_MODELS[kind].objects.all() if saved else public_link_targets(kind, self.language)
        obj = candidates.filter(pk=pk).first()
        if obj is None:
            return ""
        return link_title(kind, obj, self.language) or _("Page that is not online")

    @staticmethod
    def _split(value: str):
        kind, _sep, pk = value.partition(":")
        if kind in LINK_MODELS and pk.isascii() and pk.isdigit() and len(pk) < 10:
            return kind, int(pk)
        return None, None

    def clean_target(self):
        value = self.cleaned_data["target"]
        if not value:
            return None
        kind, pk = self._split(value)
        if kind is None:
            raise forms.ValidationError(_("Please choose the linked page again."))
        unchanged = self.item.pk and (self.item.kind, self.item.object_id) == (kind, pk)
        if not unchanged and not public_link_targets(kind, self.language).filter(pk=pk).exists():
            raise forms.ValidationError(_("Only pages that are online can be linked."))
        return kind, pk

    def clean_title(self):
        # Resolved in `clean()`, once the target is known.
        return (self.cleaned_data["title"] or "").strip()

    def clean(self):
        cleaned = super().clean()
        target, url = cleaned.get("target"), cleaned.get("url")
        if "target" in cleaned and "url" in cleaned:
            if target and url:
                self.add_error("url", _("Choose either a page on MentoroAI or an address, not both."))
            elif not target and not url:
                self.add_error("url", _("Choose a page on MentoroAI or enter an address."))
        if "title" in cleaned and not cleaned["title"]:
            obj = public_link_targets(target[0], self.language).filter(pk=target[1]).first() if target else None
            cleaned["title"] = link_title(target[0], obj, self.language)[:200] if obj is not None else ""
            if not cleaned["title"]:
                self.add_error("title", _("Please enter a link text."))
        return cleaned

    def apply_to_item(self) -> None:
        item, target = self.item, self.cleaned_data["target"]
        if target:
            item.kind, item.object_id = target
            item.content_type = DjangoContentType.objects.get_for_model(LINK_MODELS[item.kind])
        else:
            item.object_id = item.content_type = None
        item.url = self.cleaned_data["url"] or ""
        item.is_published = self.cleaned_data["is_published"]


EntryTextForm = text_form(
    ComparisonToolEntry, ("label", "summary", "pros", "cons", "special")
)


class EntryForm(EntryTextForm):
    """One compared tool. The tool is chosen once; swapping it later would
    leave texts about another tool behind."""

    tool = forms.ModelChoiceField(Tool.objects.none(), label=_("AI tool"))

    def __init__(self, *args, entry: ComparisonToolEntry, **kwargs):
        self.entry = entry
        super().__init__(*args, **kwargs)
        if entry.pk:
            del self.fields["tool"]
        else:
            self.fields["tool"].queryset = Tool.objects.order_by("pk").prefetch_related("translations")


# --- nested rows -----------------------------------------------------------------


@dataclass
class Row:
    """One nested element as shown in and read from the form."""

    key: str
    obj: object
    form: TextForm
    #: title in another language while this one has no text yet
    reference: str = ""
    items: list[Row] = field(default_factory=list)

    @property
    def is_new(self) -> bool:
        return self.obj.pk is None

    @property
    def untranslated(self) -> bool:
        """Exists, but not in the edited language, and stays that way unless
        something is typed."""
        return not self.is_new and self.form.instance.pk is None and not self.form.has_changed()

    def is_valid(self) -> bool:
        # A list, not a generator: every form must report its errors.
        return all([self.form.is_valid(), *[item.is_valid() for item in self.items]])


def translation_row(obj, language: str):
    """The stored row, or an unsaved one for a language still missing."""
    model = obj._parler_meta.root_model
    row = None
    if obj.pk:
        row = model.objects.filter(master_id=obj.pk, language_code=language).first()
    return row or model(master_id=obj.pk, language_code=language)


def _other_title(obj, language: str, name: str = "title") -> str:
    if not obj.pk:
        return ""
    rows = obj._parler_meta.root_model.objects.filter(master_id=obj.pk)
    row = rows.exclude(language_code=language).order_by("language_code").first()
    return getattr(row, name, "") if row else ""


def read_keys(data, name: str, known: set[str], *, tolerant: bool = False) -> list[str]:
    """Row keys in submitted order. ``tolerant`` is for a page that is known
    to be outdated: a row deleted meanwhile is then offered as a new one."""
    keys = data.getlist(name)
    if len(keys) > _MAX_ROWS or len(set(keys)) != len(keys):
        raise BadRequest("invalid row list")
    for key in keys:
        if not _KEY.match(key) or not (tolerant or key.startswith("new-") or key in known):
            raise BadRequest("unknown row")
    return keys


class ContentEditor:
    """See the module docstring. ``data`` is the POST data or ``None``."""

    def __init__(self, obj, language: str, data=None, files=None, *, tolerant: bool = False):
        self.obj = obj
        self.language = language
        self.data = data
        self.tolerant = tolerant
        if data is not None and data.get("form-complete") != "1":
            # Rows are deleted by leaving them out, so a truncated submission
            # must never be mistaken for a deletion.
            raise BadRequest("incomplete form")
        spec = EDITORS[obj._meta.concrete_model]
        self.settings = spec.settings(data, instance=obj, prefix="settings")
        self.text = spec.text(data, instance=translation_row(obj, language), prefix="text")
        self.writing = [self.text[name] for name in spec.writing]
        self.has_sections = hasattr(type(obj), "sections")
        self.has_entries = hasattr(type(obj), "tool_entries")
        self.sections = self._build_sections() if self.has_sections else []
        self.entries = self._build_entries() if self.has_entries else []
        self.form_error = ""

    @property
    def is_translation_new(self) -> bool:
        return self.text.instance.pk is None

    # --- building ------------------------------------------------------

    def _rows(self, name: str, queryset, make_new):
        """``(key, object)`` for each nested row, in display order."""
        existing = {str(obj.pk): obj for obj in queryset} if queryset is not None else {}
        if self.data is None:
            return list(existing.items())
        keys = read_keys(self.data, name, set(existing), tolerant=self.tolerant)
        return [(key, existing.get(key) or make_new()) for key in keys]

    def _text_kwargs(self, obj, prefix: str) -> dict:
        return {
            "instance": translation_row(obj, self.language),
            "prefix": prefix,
            # An existing row without text in this language may stay that way.
            "empty_permitted": obj.pk is not None and not obj.has_translation(self.language),
            "use_required_attribute": False,
        }

    def _build_sections(self) -> list[Row]:
        saved = self.obj.sections.order_by("order", "pk") if self.obj.pk else None
        rows = []
        for key, section in self._rows("section", saved, GuideSection):
            rows.append(self.section_row(key, section))
        return rows

    def section_row(self, key: str, section, *, with_items: bool = True) -> Row:
        prefix = f"section-{key}"
        row = Row(
            key=key,
            obj=section,
            form=SectionForm(self.data, **self._text_kwargs(section, prefix)),
            reference=_other_title(section, self.language),
        )
        if with_items:
            saved = section.items.order_by("order", "pk") if section.pk else None
            for item_key, item in self._rows(f"{prefix}-item", saved, GuideItem):
                row.items.append(self.item_row(prefix, item_key, item))
        return row

    def item_row(self, section_prefix: str, key: str, item) -> Row:
        return Row(
            key=key,
            obj=item,
            form=ItemForm(
                self.data, item=item, language=self.language,
                **self._text_kwargs(item, f"{section_prefix}-item-{key}"),
            ),
            reference=_other_title(item, self.language),
        )

    def _build_entries(self) -> list[Row]:
        saved = (
            self.obj.tool_entries.select_related("tool").order_by("position", "pk")
            if self.obj.pk
            else None
        )
        return [self.entry_row(key, entry) for key, entry in self._rows("entry", saved, ComparisonToolEntry)]

    def entry_row(self, key: str, entry) -> Row:
        return Row(
            key=key,
            obj=entry,
            form=EntryForm(self.data, entry=entry, **self._text_kwargs(entry, f"entry-{key}")),
            reference=_other_title(entry, self.language, "label"),
        )

    # --- blank rows the browser clones ----------------------------------

    def blank_section(self) -> Row:
        return self._blank().section_row("__section__", GuideSection(), with_items=False)

    def blank_item(self) -> Row:
        return self._blank().item_row("section-__section__", "__item__", GuideItem())

    def blank_entry(self) -> Row:
        return self._blank().entry_row("__entry__", ComparisonToolEntry())

    def _blank(self) -> ContentEditor:
        unbound = object.__new__(ContentEditor)
        unbound.data, unbound.language, unbound.tolerant = None, self.language, False
        return unbound

    # --- validating and saving -------------------------------------------

    def is_valid(self) -> bool:
        valid = [self.settings.is_valid(), self.text.is_valid()]
        valid += [row.is_valid() for row in (*self.sections, *self.entries)]
        valid.append(self._tools_are_distinct())
        return all(valid)

    def _tools_are_distinct(self) -> bool:
        seen, valid = set(), True
        for row in self.entries:
            tool = row.obj.tool_id
            if row.is_new:
                chosen = getattr(row.form, "cleaned_data", {}).get("tool")
                tool = chosen.pk if chosen else None
            if tool and tool in seen:
                row.form.add_error("tool" if row.is_new else None, _("This tool is already part of the comparison."))
                valid = False
            seen.add(tool)
        return valid

    @property
    def error_count(self) -> int:
        forms_ = [self.settings, self.text]
        for row in (*self.sections, *self.entries):
            forms_ += [row.form, *[item.form for item in row.items]]
        return sum(len(form.errors) for form in forms_)

    def save(self):
        """Store everything. Must run inside ``core.editorial_content``'s
        ``editing()`` or ``creating()``."""
        obj = self.settings.save()
        self._save_text(self.text, obj)
        if self.has_sections:
            self._save_sections(obj)
        if self.has_entries:
            self._save_entries(obj)
        obj._translations_cache.clear()
        return obj

    def _save_text(self, form, master) -> None:
        if form.instance.pk and not form.has_changed():
            return
        form.instance.master = master
        form.instance.language_code = self.language
        form.save()

    def _save_sections(self, guide) -> None:
        kept = [row.obj.pk for row in self.sections if row.obj.pk]
        guide.sections.exclude(pk__in=kept).delete()
        order = list(guide.sections.order_by("order", "pk").values_list("pk", "order"))
        if order != [(row.obj.pk, index) for index, row in enumerate(self.sections)]:
            # (guide, order) is unique: clear the way before renumbering.
            free_positions(guide.sections, "order", len(self.sections))
        for index, row in enumerate(self.sections):
            section = row.obj
            section.guide, section.order = guide, index
            section.save()
            if not row.untranslated:
                self._save_text(row.form, section)
            section.items.exclude(pk__in=[item.obj.pk for item in row.items if item.obj.pk]).delete()
            for item_index, item_row in enumerate(row.items):
                item = item_row.obj
                if not item_row.untranslated:
                    item_row.form.apply_to_item()
                item.section, item.order = section, item_index
                item.save()
                if not item_row.untranslated:
                    self._save_text(item_row.form, item)

    def _save_entries(self, comparison) -> None:
        kept = [row.obj.pk for row in self.entries if row.obj.pk]
        comparison.tool_entries.exclude(pk__in=kept).delete()
        for index, row in enumerate(self.entries):
            entry = row.obj
            if row.is_new:
                entry.tool = row.form.cleaned_data["tool"]
            entry.comparison, entry.position = comparison, index
            entry.save()
            if not row.untranslated:
                self._save_text(row.form, entry)
