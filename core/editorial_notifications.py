"""
Review results as notifications for the content's author.

:func:`notify_review_result` is called by the workflow primitives themselves,
inside their transaction: a refused or rolled-back action leaves no
notification, and no calling surface can forget it.
"""
from __future__ import annotations

from django.contrib.contenttypes.models import ContentType
from django.utils import timezone

from core.models.notifications import EditorialWorkflowNotification

_EVENTS = {
    "approve": EditorialWorkflowNotification.REVIEW_APPROVED,
    "request_rework": EditorialWorkflowNotification.REWORK_REQUESTED,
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


def unread_notifications(user):
    return EditorialWorkflowNotification.objects.filter(recipient=user, read_at=None)


def acknowledge(user, ids) -> int:
    """Mark ``ids`` as read - silently limited to the user's own entries."""
    return unread_notifications(user).filter(pk__in=ids).update(read_at=timezone.now())
