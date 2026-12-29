# catalog/models.py
from django.contrib.contenttypes.fields import GenericRelation
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import get_language, override
from django.utils.translation import gettext_lazy as _
from parler.fields import TranslatedField
from parler.managers import TranslatableManager, TranslatableQuerySet
from parler.models import TranslatableModel, TranslatedFields
from taggit.managers import TaggableManager

from catalog import languages


class CategoryQuerySet(TranslatableQuerySet):
    def with_public_tools(self, language_code: str):
        """Categories that lead to at least one tool, by their name."""
        public = models.Q(tools__published_at__lte=timezone.now())
        return (
            self.translated(language_code)
            .annotate(tool_count=models.Count("tools", filter=public, distinct=True))
            .filter(tool_count__gt=0)
            .order_by("translations__name", "pk")
        )


class Category(TranslatableModel):
    #: With fewer tools the page of a category says no more than the tools do.
    MIN_TOOLS_FOR_SEARCH = 3

    #: As with the tools below: a tool names its categories in every language.
    name = TranslatedField(any_language=True)
    slug = TranslatedField(any_language=True)
    description = TranslatedField(any_language=True)
    translations = TranslatedFields(
        name=models.CharField(max_length=120),
        slug=models.SlugField(_("Slug"), max_length=220, unique=True),
        description=models.TextField(blank=True),
    )
    objects = TranslatableManager.from_queryset(CategoryQuerySet)()

    class Meta:
        verbose_name = _("Category")
        verbose_name_plural = _("Categories")

    def __str__(self):
        return (
                self.safe_translation_getter("name")
                or self.safe_translation_getter("name", any_language=True)
                or f"Category {self.pk}"
        )


PRICING_MODEL_CHOICES = [
    ("free", _("Completely free")),
    ("freemium", _("Freemium (free basic, paid pro)")),
    ("subscription", _("Subscription (monthly/yearly)")),
    ("payg", _("Pay-as-you-go / usage-based")),
    ("license", _("One-time license / lifetime deal")),
    ("opensource", _("Open-source / self-hosted")),
    ("custom", _("Contact sales / custom pricing")),
    ("other", _("Other / mixed model")),
]
#: Pricing models that say by themselves that a tool can be used for free.
FREE_PRICING_MODELS = ("free", "freemium")


#: Whether people can tell a tool in their own words what to do. "" is not known
#: yet, which is why nothing is withheld for it. A text that is only processed
#: (translated, corrected, read aloud) is no instruction: that tool is "no".
PROMPT_INPUT_CHOICES = [
    ("yes", _("Yes")),
    ("some", _("Only in some functions")),
    ("no", _("No")),
]


class ToolQuerySet(TranslatableQuerySet):
    """
    Beta 8.14a: the single source of truth for a Tool's *temporal* public
    visibility.

    Tool has no editorial status/workflow field at all - `published_at`
    (DateTimeField, default=timezone.now, NOT NULL at DB level) is the only
    thing that decides whether a tool is public, and it doubles as the
    scheduled-publishing date. The rule is therefore simply:

        published_at <= now  -> public
        published_at >  now  -> not public (scheduled for later)

    A NULL published_at cannot exist (the column is NOT NULL; creating one
    raises IntegrityError), so no null-handling is needed - and `__lte`
    would exclude a NULL anyway, since SQL comparisons against NULL are
    never true.

    This deliberately covers ONLY temporal visibility. Tool's cross-language
    fallback (slug is a shared, non-translated field; PARLER_LANGUAGES has
    hide_untranslated=False, so an EN-only tool intentionally stays visible
    on the German catalog, and a DE-only tool on the English one) is a
    separate, unchanged layer - see
    catalog/tests/test_language_fallback.py.

    Chainable, imposes no ordering, and does all filtering in SQL.
    """

    def public(self, at=None):
        return self.filter(published_at__lte=at or timezone.now())

    def free_to_use(self):
        return self.filter(models.Q(free_tier=True) | models.Q(pricing_model__in=FREE_PRICING_MODELS))

    def for_prompts(self):
        """Without the tools known to take no prompts."""
        return self.exclude(prompt_input="no")


ToolManager = TranslatableManager.from_queryset(ToolQuerySet)


class Tool(TranslatableModel):
    slug = models.SlugField(_("Slug"), max_length=220, unique=True)
    vendor = models.CharField(max_length=150, blank=True)
    website = models.URLField(blank=True)
    logo = models.ImageField(upload_to="logos/", blank=True, null=True)
    #: Codes, see catalog.languages. Empty means not known, never "none".
    language_support = models.JSONField(default=list)
    pricing_model = models.CharField(
        max_length=32,
        choices=PRICING_MODEL_CHOICES,
        blank=True,
    )
    free_tier = models.BooleanField(default=False)
    prompt_input = models.CharField(max_length=8, choices=PROMPT_INPUT_CHOICES, blank=True, default="")
    #: No longer shown or edited: nobody could say how it came about. Kept with
    #: the version history until it is decided what becomes of the old values.
    rating = models.DecimalField(max_digits=3, decimal_places=1, null=True, blank=True)
    #: On the homepage, which shows the six that changed last.
    is_featured = models.BooleanField(default=False)
    published_at = models.DateTimeField(default=timezone.now)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    categories = models.ManyToManyField(Category, related_name="tools", blank=True)
    #: Neither shown nor searched; categories do that. Existing ones are kept.
    tags = TaggableManager(blank=True)
    #: The tag assignments as rows, so that version history can follow them.
    tagged_items = GenericRelation("taggit.TaggedItem")
    translations = TranslatedFields(
        name=models.CharField(max_length=250),
        short_description=models.TextField(blank=True),
        long_description=models.TextField(blank=True),
    )
    objects = ToolManager()
    ordering = ("id",)
    #: Parler falls back to English only, and reading a text of a tool that has
    #: none in English raises. Tools are shown in every language, so any text will do.
    name = TranslatedField(any_language=True)
    short_description = TranslatedField(any_language=True)
    long_description = TranslatedField(any_language=True)

    class Meta:
        verbose_name = "Tool"
        verbose_name_plural = "Tools"
        ordering = ("-updated_at", "-pk")

    def __str__(self):
        return self.safe_translation_getter("name", any_language=True) or f"Tool #{self.pk}"

    def get_absolute_url(self, language: str | None = None):
        lang = language or get_language()
        with override(lang):
            return reverse("catalog:detail", kwargs={"slug": self.slug})

    @property
    def takes_no_prompts(self) -> bool:
        return self.prompt_input == "no"

    @property
    def language_names(self) -> list[str]:
        return languages.names(self.language_support)


class PricingTier(TranslatableModel):
    tool = models.ForeignKey(Tool, on_delete=models.CASCADE, related_name="pricing", )
    translations = TranslatedFields(
        name=models.CharField(max_length=250),
        price_month=models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True, ),
        price_year=models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True, ),
        features=models.JSONField(default=list, blank=True),
    )
    objects = TranslatableManager()

    class Meta:
        verbose_name = _("Pricing tier")
        verbose_name_plural = _("Pricing tiers")

    def __str__(self):
        return f"{self.tool} – {self.safe_translation_getter('name', any_language=True)}"


class AffiliateProgram(models.Model):
    COMMISSION_CHOICES = (
        ("flat", _("Flat")),
        # xgettext:no-python-format
        ("percent", _("% of sales")),
        ("recurring", _("Recurring")),
    )
    tool = models.ForeignKey(Tool, on_delete=models.CASCADE, related_name="affiliates")
    network = models.CharField(max_length=250, blank=True)
    program_url = models.URLField(blank=True)
    commission_type = models.CharField(
        max_length=30, choices=COMMISSION_CHOICES, default="percent"
    )
    commission_value = models.CharField(
        max_length=30, blank=True
    )  # i.e. "30%" oder "€50"
    cookie_days = models.IntegerField(default=30)
    tracking_note = models.CharField(max_length=250, blank=True)

    class Meta:
        verbose_name = _("Affiliate-Program")
        verbose_name_plural = _("Affiliate-Programs")

    def __str__(self):
        return f"Affiliate: {self.tool}"
