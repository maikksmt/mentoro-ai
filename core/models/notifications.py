from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class EditorialWorkflowNotification(models.Model):
    """
    "Your content was reviewed" - one row per review result and recipient.

    Written in the same transaction as the workflow action, read by the Studio
    badge and dashboard. ``content_label`` keeps the entry meaningful after the
    content itself was hard-deleted, which is why there is a plain
    ``object_id`` and no foreign key to the content.
    """

    REVIEW_APPROVED = "review_approved"
    REWORK_REQUESTED = "rework_requested"
    #: ``note`` holds the reason as a ``core.editorial_workflow.Refusal`` value.
    PLANNED_PUBLICATION_FAILED = "planned_publication_failed"
    EVENT_TYPES = (
        (REVIEW_APPROVED, _("Review approved")),
        (REWORK_REQUESTED, _("Rework requested")),
        (PLANNED_PUBLICATION_FAILED, _("Not published as planned")),
    )

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="editorial_notifications",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="+",
    )
    event_type = models.CharField(max_length=32, choices=EVENT_TYPES)
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE, related_name="+")
    object_id = models.PositiveBigIntegerField()
    content_label = models.CharField(max_length=255)
    note = models.TextField(blank=True)
    #: Fingerprint of the content the decision was made about.
    content_fingerprint = models.CharField(max_length=64, blank=True)
    idempotency_key = models.CharField(max_length=200, unique=True)
    created_at = models.DateTimeField(default=timezone.now)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = _("Editorial notification")
        verbose_name_plural = _("Editorial notifications")
        ordering = ("-created_at", "-pk")
        indexes = (
            models.Index(fields=["recipient", "read_at"], name="core_notif_recipient_read"),
        )

    def __str__(self):
        return f"{self.event_type}: {self.content_label}"
