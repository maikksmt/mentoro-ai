"""Forms for catalogue, glossary, categories and tags - data without a review
workflow. Same nested-row technique as :mod:`studio.forms.content`."""
from __future__ import annotations

import uuid
from dataclasses import dataclass

from django import forms
from django.core.exceptions import BadRequest
from django.db.models import Count
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from taggit.models import Tag

from catalog import languages
from catalog.models import (
    FREE_PRICING_MODELS,
    PROMPT_INPUT_CHOICES,
    AffiliateProgram,
    Category,
    PricingTier,
    Tool,
)
from glossary.explanation import readable_entities, same_content, with_paragraphs
from glossary.models import GlossaryTerm
from studio.forms.content import read_keys, translation_row
from studio.forms.fields import (
    RichTextWidget,
    SplitChoices,
    clean_public_richtext,
    free_slug,
    style_fields,
)
from studio.state import language_name

SLUG_HELP = _("Last part of the page's address. Leave empty to derive it from the name.")


class StyledModelForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        style_fields(self)


def refuse_duplicate(form, name: str, others) -> str:
    """The value of a name field, unless another entry already has that name.
    An existing duplicate can still be edited."""
    value = " ".join(form.cleaned_data[name].split())
    if name in form.changed_data and others.filter(**{f"{name}__iexact": value}).exists():
        raise forms.ValidationError(_("An entry with this name already exists. Please use that one or choose another name."))
    return value


class ToolForm(StyledModelForm):
    languages = forms.CharField(
        label=_("Supported languages"),
        required=False,
        help_text=_("Languages of the user interface according to the provider. Two-letter codes separated by commas, such as de, en, fr; “+” for more. Leave empty if unknown."),
    )
    #: Shown behind a disclosure: set once, or by the way.
    TECHNICAL = ("published_at", "is_featured", "slug")

    class Meta:
        model = Tool
        fields = (
            "vendor", "website", "logo", "categories", "pricing_model",
            "free_tier", "prompt_input", "published_at", "is_featured", "slug",
        )
        # The version history also names what is no longer edited.
        labels = {  # noqa: RUF012
            "slug": _("Web address"),
            "vendor": _("Provider"),
            "website": _("Website"),
            "logo": _("Logo"),
            "categories": _("Categories"),
            "tags": _("Tags"),
            "pricing_model": _("Pricing model"),
            "free_tier": _("Can be used for free"),
            "prompt_input": _("Takes prompts"),
            "rating": _("Rating (0 to 5)"),
            "is_featured": _("Show on the homepage"),
            "published_at": _("Visible from"),
        }
        help_texts = {  # noqa: RUF012
            "slug": SLUG_HELP,
            "website": _("Without it the page has no button to the provider."),
            "categories": _("What people mainly use the tool for: one to three. Similar tools are found by them."),
            "free_tier": _("A free plan or a free basic version, not just a trial period. Implied by “Completely free”."),
            "prompt_input": _("Can people tell it in their own words what to do? Choose “No” if it only has buttons and settings, or only processes a text: translating, correcting, reading aloud. Then it is not suggested for prompts. Name the functions in the description if it is only some."),
            "is_featured": _("The homepage shows the six chosen tools that changed last."),
            "published_at": _("A date in the future keeps the tool hidden until then."),
        }
        widgets = {  # noqa: RUF012
            "categories": SplitChoices(),
            "published_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["slug"].required = False
        self.fields["categories"].queryset = Category.objects.order_by("pk").prefetch_related("translations")
        self.fields["languages"].initial = ", ".join(self.instance.language_support or [])
        self.fields["prompt_input"].choices = [("", _("Not classified yet")), *PROMPT_INPUT_CHOICES]
        # "Freemium" says the same as a paid model plus "can be used for free".
        self.fields["pricing_model"].choices = [
            choice for choice in self.fields["pricing_model"].choices
            if choice[0] != "freemium" or self.instance.pricing_model == "freemium"
        ]

    @property
    def everyday_fields(self) -> list:
        return [field for field in self if field.name not in self.TECHNICAL]

    @property
    def technical_fields(self) -> list:
        return [self[name] for name in self.TECHNICAL]

    @property
    def technical_open(self) -> bool:
        return self.instance.published_at > timezone.now() or any(self[name].errors for name in self.TECHNICAL)

    def clean_languages(self):
        try:
            return languages.normalized(self.cleaned_data["languages"].split(","))
        except languages.UnknownLanguageCode as error:
            raise forms.ValidationError(
                _("“%(code)s” is not a known language code. Please enter the full name of the language."),
                params={"code": str(error)},
            ) from error

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("pricing_model") in FREE_PRICING_MODELS:
            cleaned["free_tier"] = True
        return cleaned

    def save(self, commit=True):
        self.instance.language_support = self.cleaned_data["languages"]
        return super().save(commit)


class ToolTextForm(StyledModelForm):
    class Meta:
        model = Tool._parler_meta.root_model
        fields = ("name", "short_description", "long_description")
        labels = {  # noqa: RUF012
            "name": _("Name"),
            "short_description": _("Short description"),
            "long_description": _("Full description"),
        }
        widgets = {  # noqa: RUF012
            "short_description": RichTextWidget(size="compact", blueprints=False),
            "long_description": RichTextWidget(),
        }

    def clean_short_description(self):
        return clean_public_richtext(self.cleaned_data["short_description"], self.initial.get("short_description"))

    def clean_long_description(self):
        return clean_public_richtext(self.cleaned_data["long_description"], self.initial.get("long_description"))


class TierForm(StyledModelForm):
    feature_lines = forms.CharField(
        label=_("Features"), required=False, help_text=_("One feature per line."),
        widget=forms.Textarea(attrs={"rows": 4}),
    )

    class Meta:
        model = PricingTier._parler_meta.root_model
        fields = ("name", "price_month", "price_year")
        labels = {  # noqa: RUF012
            "name": _("Plan"),
            "price_month": _("Price per month"),
            "price_year": _("Price per year"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["feature_lines"].initial = "\n".join(self.instance.features or [])

    def save(self, commit=True):
        lines = self.cleaned_data["feature_lines"].splitlines()
        self.instance.features = [line.strip() for line in lines if line.strip()]
        return super().save(commit)


class AffiliateForm(StyledModelForm):
    class Meta:
        model = AffiliateProgram
        fields = (
            "network", "program_url", "commission_type", "commission_value", "cookie_days", "tracking_note",
        )
        labels = {  # noqa: RUF012
            "network": _("Network"),
            "program_url": _("Address of the programme"),
            "commission_type": _("Commission type"),
            "commission_value": _("Commission"),
            "cookie_days": _("Cookie duration in days"),
            "tracking_note": _("Internal note"),
        }


@dataclass
class ReferenceRow:
    key: str
    obj: object
    form: forms.ModelForm
    reference: str = ""

    @property
    def is_new(self) -> bool:
        return self.obj.pk is None


class ReferenceEditor:
    """Settings plus one language of a translated object."""

    has_languages = True
    settings: forms.ModelForm
    text: forms.ModelForm | None = None

    def forms(self) -> list:
        return [form for form in (self.settings, self.text) if form is not None]

    def is_valid(self) -> bool:
        return all([form.is_valid() for form in self.forms()])  # noqa: C419 - no short circuit

    @property
    def error_count(self) -> int:
        return sum(len(form.errors) for form in self.forms())

    def _save_text(self, form, master) -> None:
        form.instance.master = master
        form.instance.language_code = self.language
        form.save()


class ToolEditor(ReferenceEditor):
    def __init__(self, obj, language, data=None, files=None):
        self.obj, self.language, self.data = obj, language, data
        if data is not None and data.get("form-complete") != "1":
            raise BadRequest("incomplete form")
        self.settings = ToolForm(data, files, instance=obj, prefix="settings")
        self.text = ToolTextForm(data, instance=translation_row(obj, language), prefix="text")
        self.tiers = [
            self._tier(key, tier) for key, tier in self._rows("tier", obj.pricing, PricingTier)
        ]
        self.affiliates = [
            self._affiliate(key, program)
            for key, program in self._rows("affiliate", obj.affiliates, AffiliateProgram)
        ]

    def _rows(self, name, manager, model):
        existing = {str(row.pk): row for row in manager.order_by("pk")} if self.obj.pk else {}
        if self.data is None:
            return list(existing.items())
        keys = read_keys(self.data, name, set(existing))
        return [(key, existing.get(key) or model()) for key in keys]

    def _tier(self, key, tier, *, data=None) -> ReferenceRow:
        data = self.data if data is None else None
        return ReferenceRow(
            key, tier,
            TierForm(
                data, instance=translation_row(tier, self.language), prefix=f"tier-{key}",
                empty_permitted=tier.pk is not None and not tier.has_translation(self.language),
                use_required_attribute=False,
            ),
            reference=tier.safe_translation_getter("name", any_language=True) or "" if tier.pk else "",
        )

    def _affiliate(self, key, program, *, data=None) -> ReferenceRow:
        data = self.data if data is None else None
        return ReferenceRow(key, program, AffiliateForm(data, instance=program, prefix=f"affiliate-{key}"))

    def blank_tier(self):
        return self._tier("__tier__", PricingTier(), data=False)

    def blank_affiliate(self):
        return self._affiliate("__affiliate__", AffiliateProgram(), data=False)

    def forms(self):
        return [*super().forms(), *[row.form for row in (*self.tiers, *self.affiliates)]]

    def save(self):
        if not self.settings.cleaned_data["slug"]:
            self.settings.instance.slug = self.settings.initial.get("slug") or free_slug(
                Tool, self.text.cleaned_data["name"], exclude_pk=self.obj.pk, fallback="tool"
            )
        tool = self.settings.save()
        self._save_text(self.text, tool)
        tool.pricing.exclude(pk__in=[row.obj.pk for row in self.tiers if row.obj.pk]).delete()
        tool.affiliates.exclude(pk__in=[row.obj.pk for row in self.affiliates if row.obj.pk]).delete()
        for row in self.tiers:
            row.obj.tool = tool
            row.obj.save()
            untouched = row.form.instance.pk is None and not row.is_new and not row.form.has_changed()
            if not untouched:
                self._save_text(row.form, row.obj)
        for row in self.affiliates:
            row.form.instance.tool = tool
            row.form.save()
        tool._translations_cache.clear()
        return tool


class CategoryForm(StyledModelForm):
    class Meta:
        model = Category._parler_meta.root_model
        fields = ("name", "slug", "description")
        labels = {"name": _("Name"), "slug": _("Web address"), "description": _("Description")}  # noqa: RUF012
        help_texts = {  # noqa: RUF012
            "name": _("What people want to do, not a product or a vendor. A new category is worth it from three tools."),
            "slug": SLUG_HELP,
            "description": _("One or two sentences. Search engines show them with the page of the category."),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["slug"].required = False

    def clean_name(self):
        others = type(self.instance).objects.filter(language_code=self.instance.language_code)
        return refuse_duplicate(self, "name", others.exclude(master=self.instance.master_id))

    def clean_slug(self):
        return self.cleaned_data["slug"] or self.instance.slug or free_slug(
            type(self.instance), self.cleaned_data.get("name", ""),
            exclude_pk=self.instance.pk, fallback="category",
        )


class CategoryEditor(ReferenceEditor):
    def __init__(self, obj, language, data=None, files=None):
        self.obj, self.language = obj, language
        self.settings = CategoryForm(data, instance=translation_row(obj, language), prefix="settings")

    def save(self):
        if self.obj.pk is None:
            self.obj.save()
        self._save_text(self.settings, self.obj)
        self.obj._translations_cache.clear()
        return self.obj


class TermInAnotherLanguage(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return f"{obj.term} ({language_name(obj.language)})"


class GlossaryForm(StyledModelForm):
    translation_of = TermInAnotherLanguage(
        queryset=GlossaryTerm.objects.none(),
        required=False,
        label=_("Same term in another language"),
        help_text=_("Readers can switch between linked terms."),
        empty_label=_("not linked"),
    )

    class Meta:
        model = GlossaryTerm
        fields = ("term", "slug", "category", "short_definition", "long_definition")
        labels = {  # noqa: RUF012
            "term": _("Term"),
            "slug": _("Web address"),
            "category": _("Topic"),
            "short_definition": _("Short definition"),
            "long_definition": _("Detailed explanation"),
        }
        help_texts = {  # noqa: RUF012
            "slug": SLUG_HELP,
            "category": _("Readers can filter by it. Choose an existing topic if one fits."),
            "short_definition": _("One sentence without formatting. It appears in the list, in search results and at the top of the page."),
        }
        widgets = {  # noqa: RUF012
            "category": forms.TextInput(attrs={"list": "glossary-topics", "autocomplete": "off"}),
            "short_definition": forms.Textarea(attrs={"rows": 3}),
            "long_definition": RichTextWidget(),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["slug"].required = False
        term = self.instance
        self._stored_explanation = term.long_definition
        taken = GlossaryTerm.objects.filter(language=term.language).exclude(
            translation_group=term.translation_group
        ).values("translation_group")
        self.fields["translation_of"].queryset = (
            GlossaryTerm.objects.exclude(language=term.language).exclude(translation_group__in=taken)
        )
        self.linked = GlossaryTerm.objects.filter(
            translation_group=term.translation_group
        ).exclude(language=term.language).first()
        self.initial["translation_of"] = self.linked and self.linked.pk
        # Terms from before the editor have sentences without a paragraph. The
        # editor would add the paragraphs anyway.
        self.initial["long_definition"] = with_paragraphs(term.long_definition)

    @property
    def topics(self) -> list[str]:
        """What the other terms in this language use, most frequent first."""
        return list(
            GlossaryTerm.objects.filter(language=self.instance.language).exclude(category="")
            .order_by().values("category").annotate(uses=Count("pk"))
            .order_by("-uses", "category").values_list("category", flat=True)
        )

    def clean_term(self):
        others = GlossaryTerm.objects.filter(language=self.instance.language)
        return refuse_duplicate(self, "term", others.exclude(pk=self.instance.pk))

    @property
    def link_suggestion(self) -> GlossaryTerm | None:
        """A term with the same address that nobody has linked so far."""
        if self.linked is not None or not self.instance.slug:
            return None
        return self.fields["translation_of"].queryset.filter(slug=self.instance.slug).first()

    def clean_long_definition(self):
        """Online at once, so the rules for public texts apply. Text the
        editor only wrote down differently stays as it is stored."""
        before = self.initial["long_definition"]
        value = clean_public_richtext(self.cleaned_data["long_definition"].replace("\r\n", "\n"), before)
        return self._stored_explanation if same_content(value, before) else readable_entities(value)

    def _link(self, other):
        """Join the chosen term's group, or leave the shared one."""
        if other is not None:
            self.instance.translation_group = other.translation_group
        elif self.linked is not None:
            self.instance.translation_group = uuid.uuid4()

    def clean(self):
        cleaned = super().clean()
        if "translation_of" in cleaned:
            self._link(cleaned["translation_of"])
        same_language = GlossaryTerm.objects.filter(language=self.instance.language)
        slug = cleaned.get("slug") or self.initial.get("slug")
        if "slug" in cleaned:
            if not slug:
                slug = free_slug_in(same_language, cleaned.get("term", ""))
            elif same_language.filter(slug=slug).exclude(pk=self.instance.pk).exists():
                self.add_error("slug", _("This address is already in use. Please choose another one."))
            cleaned["slug"] = slug
        return cleaned


def free_slug_in(queryset, term: str) -> str:
    """Glossary addresses are unique per language, not globally."""

    class _Scoped:
        objects = queryset

    return free_slug(_Scoped, term, fallback="term")[:150]


class GlossaryEditor(ReferenceEditor):
    """A term in one language; its translations are separate rows sharing a
    ``translation_group``."""

    def __init__(self, obj, language, data=None, files=None):
        self.obj, self.language = obj, language
        self.settings = GlossaryForm(data, instance=obj, prefix="settings")

    def save(self):
        self.settings.instance.updated_at = timezone.now()
        return self.settings.save()


class TagForm(StyledModelForm):
    class Meta:
        model = Tag
        fields = ("name", "slug")
        labels = {"name": _("Name"), "slug": _("Web address")}  # noqa: RUF012
        help_texts = {"slug": SLUG_HELP}  # noqa: RUF012

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["slug"].required = False

    def clean_name(self):
        return refuse_duplicate(self, "name", Tag.objects.exclude(pk=self.instance.pk))

    def clean_slug(self):
        return self.cleaned_data["slug"] or self.instance.slug or free_slug(
            Tag, self.cleaned_data.get("name", ""), exclude_pk=self.instance.pk, fallback="tag",
        )[:100]


class TagEditor(ReferenceEditor):
    has_languages = False

    def __init__(self, obj, language, data=None, files=None):
        self.obj, self.language = obj, language
        self.settings = TagForm(data, instance=obj, prefix="settings")

    def save(self):
        return self.settings.save()
