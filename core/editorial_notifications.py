"""
Review results as notifications for the content's author.

:func:`notify_review_result` is called by the workflow primitives themselves,
inside their transaction: a refused or rolled-back action leaves no
notification, and no calling surface can forget it.
"""
from __future__ import annotations

from django.apps import apps
from django.contrib.contenttypes.models import ContentType
from django.db.models import Exists, OuterRef, Q
from django.utils import timezone

from core.models.editorial import EditorialWorkflowMixin
from core.models.notifications import EditorialWorkflowNotification

_EVENTS = {
    "approve": EditorialWorkflowNotification.REVIEW_APPROVED,
    "request_rework": EditorialWorkflowNotification.REWORK_REQUESTED,
}

#: The status a result leads to. Once the content has another one, it was
#: published, submitted again, edited or archived: the result is settled.
_OPEN_WHILE = {
    EditorialWorkflowNotification.REVIEW_APPROVED: {"status": EditorialWorkflowMixin.STATUS_APPROVED},
    EditorialWorkflowNotification.REWORK_REQUESTED: {"status": EditorialWorkflowMixin.STATUS_REWORK},
    # A new date settles it as well.
    EditorialWorkflowNotification.PLANNED_PUBLICATION_FAILED: {
        "status": EditorialWorkflowMixin.STATUS_APPROVED, "publish_at": None,
    },
}


def notify_review_result(obj, *, transition: str, actor) -> None:
    """
    Tell the author how the review ended. Nobody is notified about their own
    action. The key names the submission and its result, so repeating the same
    decision adds nothing while a new review cycle does.
    """
    event_type = _EVENTS.get(transition)
    if event_type is None or obj.author_id is None or obj.author_id == actor.pk:
        return
    cycle = obj.submitted_for_review_at.isoformat() if obj.submitted_for_review_at else "-"
    key = f"{event_type}:{obj._meta.label_lower}:{obj.pk}:{cycle}"
    EditorialWorkflowNotification.objects.get_or_create(
        idempotency_key=key,
        defaults={
            "recipient_id": obj.author_id,
            "actor": actor,
            "event_type": event_type,
            "content_type": ContentType.objects.get_for_model(obj),
            "object_id": obj.pk,
            "content_label": str(obj)[:255],
            "note": obj.review_note if transition == "request_rework" else "",
            "content_fingerprint": obj.review_payload_fingerprint,
        },
    )


def notify_planned_publication_failed(obj, *, reason: str) -> None:
    """Tell the author that the planned version did not go online, and why."""
    if obj.author_id is None:
        return
    event_type = EditorialWorkflowNotification.PLANNED_PUBLICATION_FAILED
    EditorialWorkflowNotification.objects.get_or_create(
        idempotency_key=f"{event_type}:{obj._meta.label_lower}:{obj.pk}:{obj.publish_at.isoformat()}",
        defaults={
            "recipient_id": obj.author_id,
            "event_type": event_type,
            "content_type": ContentType.objects.get_for_model(obj),
            "object_id": obj.pk,
            "content_label": str(obj)[:255],
            "note": reason,
            "content_fingerprint": obj.review_payload_fingerprint,
        },
    )


def _unread(user):
    return EditorialWorkflowNotification.objects.filter(recipient=user, read_at=None)


def unread_notifications(user):
    """
    Unread results that still leave the author something to do.

    Compared with the content's current status instead of being marked as read
    by each action, so entries from before this rule are covered as well. Only
    the newest result per content counts. Results about deleted content stay
    until they are acknowledged.
    """
    newer = EditorialWorkflowNotification.objects.filter(
        recipient=user,
        content_type=OuterRef("content_type"),
        object_id=OuterRef("object_id"),
        pk__gt=OuterRef("pk"),
    )
    entries = _unread(user).exclude(Exists(newer))
    models = [model for model in apps.get_models() if issubclass(model, EditorialWorkflowMixin)]
    for model, content_type in ContentType.objects.get_for_models(*models).items():
        content = model._default_manager.filter(pk=OuterRef("object_id"))
        for event_type, state in _OPEN_WHILE.items():
            settled = Exists(content.exclude(**state))
            entries = entries.exclude(Q(settled, content_type=content_type, event_type=event_type))
    return entries


def acknowledge(user, ids) -> int:
    """Mark ``ids`` as read - silently limited to the user's own entries."""
    return _unread(user).filter(pk__in=ids).update(read_at=timezone.now())
