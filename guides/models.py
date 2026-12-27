import logging

from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Case, IntegerField, Q, Value, When
from django.urls import reverse
from django.utils.translation import get_language
from django.utils.translation import gettext_lazy as _
from parler.models import TranslatableModel, TranslatedFields
from parler.utils.context import switch_language

from catalog.models import Category, Tool
from core.models.editorial import (
    EditorialManager,
    EditorialQuerySet,
    EditorialWorkflowMixin,
    get_snapshot_field,
    public_date_expression,
)

logger = logging.getLogger(__name__)


class GuideQuerySet(EditorialQuerySet):
    def public_starter_q(self) -> Q:
        """The guide visitors know as the starter guide. ``is_starter`` itself
        is a draft field and only counts for content published before
        ``live_structure`` recorded it."""
        return Q(live_structure__is_starter=True) | (
            ~Q(live_structure__has_key="is_starter") & Q(is_starter=True)
        ) | Q(live_structure__isnull=True, is_starter=True)

    def ordered_for_listing(self):
        """Starter first, then what was published most recently. Neither
        depends on draft fields, so editing never reorders the public list."""
        return self.annotate(
            _starter_rank=Case(
                When(self.public_starter_q(), then=Value(0)),
                default=Value(1),
                output_field=IntegerField(),
            )
        ).order_by("_starter_rank", public_date_expression().desc(), "-published_at", "-pk")

    def visible_in_language(self, language_code):
        """
        Public guides that have an actual translation in language_code -
        never a fallback from another language (mirrors
        Prompt.objects.visible_in_language() from Beta 8.8). Introduced in
        Beta 8.9a for get_latest_items() ("Aktuelle Inhalte") only; extended
        in Beta 8.10 to also back GuideListView, GuideDetailView,
        related_guides() and the guides_count inventory figure, so all
        public Guide surfaces share one strict, language- and status-correct
        query (see Beta 8.10 report for the confirmed 404/500/wrong-language
        detail-page bugs this closes).

        Status rule uses visible_on_site() (published, or one of the editing
        statuses with a provable past publication) - not the stricter
        published() - so a guide with an in-progress revision keeps showing
        its last published live version instead of disappearing from public
        view.

        Beta 11.11D1 added the live-snapshot language gate
        (``EditorialQuerySet.in_public_language``) that Use Case and
        Comparison already carried since Beta 11.7/11.9, for the same reason
        spelled out on ``PromptQuerySet.visible_in_language``:
        ``translated()`` alone only proves a translation *row* exists, and
        D1's widening of visible_on_site() to ``draft`` would otherwise let
        an edited guide serve a never-published translation.
        """
        return self.visible_on_site().in_public_language(language_code)


GuideManager = EditorialManager.from_queryset(GuideQuerySet)


class Guide(EditorialWorkflowMixin, TranslatableModel):
    live_i18n = models.JSONField(default=dict, blank=True)
    LIVE_SNAPSHOT_FIELDS = ("slug", "public_slug", "title", "intro", "body")
    translations = TranslatedFields(
        title=models.CharField(_("Title"), max_length=200),
        intro=models.TextField(_("Intro"), blank=True),
        body=models.TextField(_("Body"), blank=True),
        slug=models.SlugField(_("Slug"), max_length=220, unique=True),
        public_slug=models.SlugField(_("Public slug"), max_length=220, unique=True, null=True, blank=True),
    )
    categories = models.ManyToManyField(Category, blank=True)
    tools = models.ManyToManyField(Tool, blank=True)
    is_starter = models.BooleanField(
        _("Starter guide"),
        default=False,
        help_text=_("Shown first in the guide list and used as the homepage starter CTA."),
    )

    objects = GuideManager()

    class Meta:
        verbose_name = _("Guide")
        verbose_name_plural = _("Guides")
        constraints = (
            models.UniqueConstraint(
                fields=["is_starter"],
                condition=Q(is_starter=True, status=EditorialWorkflowMixin.STATUS_PUBLISHED),
                name="guide_single_published_starter",
                violation_error_message=_("Another guide is already published as the starter guide."),
            ),
        )

    def __str__(self):
        return self.safe_translation_getter("title", any_language=True) or f"Guide #{self.pk}"

    def clean(self):
        super().clean()
        # Mirrors guide_single_published_starter without relying on Django's
        # constraint.validate(): that mechanism silently no-ops whenever its
        # condition references a field excluded from full_clean() (here:
        # "status", which GuideAdmin marks readonly and therefore excludes),
        # so it never actually surfaces this conflict in the admin form.
        if self.is_starter and self.status == EditorialWorkflowMixin.STATUS_PUBLISHED:
            conflict_exists = (
                Guide.objects.filter(is_starter=True, status=EditorialWorkflowMixin.STATUS_PUBLISHED)
                .exclude(pk=self.pk)
                .exists()
            )
            if conflict_exists:
                raise ValidationError(
                    {"is_starter": _("Another guide is already published as the starter guide.")}
                )

    def _current_values_for(self, lang: str) -> dict:
        """
        Liest die aktuellen (Draft/DB) Werte sicher in einer Sprache aus.

        Nur als Legacy-Fallback verwendet, wenn kein Snapshot existiert -
        deshalb ausschließlich dieselbe Sprache: has_translation(lang) muss
        zuerst geprüft werden, da safe_translation_getter() sonst über
        Parlers eigenen (PARLER_LANGUAGES-)Fallback stillschweigend eine
        andere Sprache liefern würde.
        """
        if not self.has_translation(lang):
            return {}
        with switch_language(self, lang):
            return {
                "slug": self.safe_translation_getter("slug"),
                "public_slug": self.safe_translation_getter("public_slug"),
                "title": self.safe_translation_getter("title"),
                "intro": self.safe_translation_getter("intro"),
                "body": self.safe_translation_getter("body"),
            }

    def get_display_value(self, field: str, language: str | None = None) -> str | None:
        """
        Prefer live snapshot (if available) or fallback to current draft values.
        This keeps the list stable during review.
        """
        lang = language or get_language()
        live_value = self.get_live_value(field, lang)
        if live_value is not None:
            return live_value
        return self._current_values_for(lang).get(field)

    def get_absolute_url(self, language: str | None = None):
        lang = language or get_language()
        live_slug = self.get_live_value("public_slug", lang) or self.get_live_value("slug", lang)
        if live_slug:
            return reverse("guides:detail", kwargs={"slug": live_slug})
        if self.live_i18n:
            # Published, but not in this language: a draft address must not
            # leave the Studio, and another language's would be a dead link.
            return "#"
        curr = self._current_values_for(lang)
        slug = curr.get("public_slug") or curr.get("slug")
        if slug:
            return reverse("guides:detail", kwargs={"slug": slug})
        for lng in self.get_available_languages():
            curr = self._current_values_for(lng)
            slug = curr.get("public_slug") or curr.get("slug")
            if slug:
                return reverse("guides:detail", kwargs={"slug": slug})

        return "#"

    def on_after_publish(self):
        self.is_published = True
        for lang in self.get_available_languages():
            with switch_language(self, lang):
                if self.slug and self.public_slug != self.slug:
                    self.public_slug = self.slug
        try:
            sections = self.sections.all()
        except Exception:  # noqa: BLE001 - a broken sections lookup must not block the snapshot
            sections = []

        for section in sections:
            if not hasattr(section, "get_available_languages"):
                continue

            live = {}
            for lang in section.get_available_languages():
                curr = section._current_values_for(lang)
                live[lang] = {fname: curr.get(fname) for fname in getattr(section, "SECTION_LIVE_FIELDS", ())}

            section.live_i18n = live
            try:
                section.save(update_fields=["live_i18n"])
            except Exception:
                logger.exception("Failed to save live_i18n snapshot for %r", section)

    @property
    def public_is_starter(self) -> bool:
        """See :meth:`GuideQuerySet.public_starter_q`."""
        return (self.live_structure or {}).get("is_starter", self.is_starter)

    @property
    def display_title(self):
        return self.get_display_value("title")

    @property
    def display_intro(self):
        return self.get_display_value("intro")

    @property
    def display_body(self):
        return self.get_display_value("body")


class GuideSection(TranslatableModel):
    guide = models.ForeignKey(Guide, on_delete=models.CASCADE, related_name="sections")
    order = models.PositiveIntegerField(default=0)
    live_i18n = models.JSONField(default=dict, blank=True)
    SECTION_LIVE_FIELDS = ("title", "body")

    translations = TranslatedFields(
        title=models.CharField(_("Title"), max_length=200),
        body=models.TextField(_("Body"), blank=True),
    )

    class Meta:
        ordering = ("order", "id")
        verbose_name = _("Guide Section")
        verbose_name_plural = _("Guide Sections")
        constraints = (
            models.UniqueConstraint(fields=["guide", "order"], name="guidesection_order_unique_per_guide"),
        )

    def __str__(self):
        t = getattr(self, "title", "") or "(untitled)"
        return f"{self.guide_id} · {self.order} · {t}"

    def _current_values_for(self, lang: str) -> dict:
        """
        Nur als Legacy-Fallback verwendet, wenn kein Snapshot existiert -
        deshalb ausschließlich dieselbe Sprache (siehe Guide._current_values_for).
        """
        if not self.has_translation(lang):
            return {}
        with switch_language(self, lang):
            return {
                "title": self.safe_translation_getter("title"),
                "body": self.safe_translation_getter("body"),
            }

    def get_live_value(self, field: str, language: str | None = None):
        """
        Returns the authoritative published-snapshot value for `field` in
        `language` - never falls back to another language. Returns None
        only when live_i18n itself is completely empty/missing, signaling
        get_display_value() to fall back to the current same-language
        draft value instead (see core.models.editorial.get_snapshot_field()).
        """
        lang = language or get_language()
        is_published, value = get_snapshot_field(
            self.live_i18n, language_code=lang, field_name=field,
        )
        return value if is_published else None

    def get_display_value(self, field: str, language: str | None = None):
        lang = language or get_language()
        live_value = self.get_live_value(field, lang)
        if live_value is not None:
            return live_value
        return self._current_values_for(lang).get(field)

    @property
    def display_title(self):
        return self.get_display_value("title")

    @property
    def display_body(self):
        return self.get_display_value("body")


CONTENT_KIND_CHOICES = (
    ("guide", "Guide"),
    ("prompt", "Prompt"),
    ("usecase", "UseCase"),
    ("tool", "Tool"),
    ("comparison", "Comparison"),
)


class GuideItem(TranslatableModel):
    section = models.ForeignKey(GuideSection, on_delete=models.CASCADE, related_name="items")
    kind = models.CharField(max_length=20, choices=CONTENT_KIND_CHOICES, default="guide")
    content_type = models.ForeignKey(
        ContentType,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        limit_choices_to=(
                Q(app_label="guides", model="guide") |
                Q(app_label="prompts", model="prompt") |
                Q(app_label="usecases", model="usecase") |
                Q(app_label="catalog", model="tool") |
                Q(app_label="compare", model="comparison")
        ),
    )
    object_id = models.PositiveIntegerField(null=True, blank=True)
    content_object = GenericForeignKey("content_type", "object_id")
    url = models.URLField(blank=True)
    order = models.PositiveIntegerField(default=0)
    is_published = models.BooleanField(default=True)
    translations = TranslatedFields(
        title=models.CharField(_("Title"), max_length=200),
        teaser=models.TextField(_("Teaser"), blank=True),
    )

    class Meta:
        indexes = (
            models.Index(fields=["content_type", "object_id"]),
        )
        ordering = ("order", "id")
        verbose_name = _("Guide Item")
        verbose_name_plural = _("Guide Items")

    def __str__(self):
        return f"{self.kind} item #{self.pk}"

    def get_title(self):
        if getattr(self, "title", None):
            return self.title
        obj = self.content_object
        return (
                getattr(obj, "title", None)
                or getattr(obj, "name", None)
                or "Item"
        )

    def get_teaser(self):
        if getattr(self, "teaser", None):
            return self.teaser
        obj = self.content_object
        return (
                getattr(obj, "teaser", None)
                or getattr(obj, "body", None)
                or ""
        )

    def get_url(self):
        if self.url:
            return self.url
        obj = self.content_object
        if obj and hasattr(obj, "get_absolute_url"):
            return obj.get_absolute_url()
        return "#"

    def clean(self):
        from django.core.exceptions import ValidationError
        if not (self.content_type and self.object_id) and not self.url:
            raise ValidationError(_("Either content_object (content_type + object_id) OR a URL."))
