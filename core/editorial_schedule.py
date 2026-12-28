"""
Publishing at a planned time.

An author sets a date with :func:`plan_publication`; :func:`publish_due`, called
every minute by the ``publish_scheduled`` command, publishes what is due. It
takes the same way as the button "Publish" (:func:`core.editorial_workflow.perform`):
a date replaces neither the review nor any check, and until it is reached the
content is ordinary approved content that no visitor sees.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

import reversion
from django.apps import apps
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from core.editorial_actions import EditorialAction
from core.editorial_content import lock_content, workflow_token
from core.editorial_notifications import notify_planned_publication_failed
from core.editorial_workflow import Refusal, WorkflowRefused, perform
from core.models.editorial import EditorialWorkflowMixin
from core.retired import is_retired

logger = logging.getLogger(__name__)

#: A date can be set from the first draft on. What is published or archived has
#: no next version yet.
PLANNABLE = ("draft", "review", "rework", "approved")


def plan_publication(obj, publish_at, *, actor, token: str):
    """
    Set the date, or remove it with ``None``. Returns the updated object or
    raises :class:`WorkflowRefused`. Neither content nor approval change.
    """
    model = obj._meta.concrete_model
    if is_retired(model):
        raise WorkflowRefused(Refusal.RETIRED)
    with transaction.atomic():
        locked = lock_content(model, obj.pk)
        if not actor.has_perm("content.publish", locked):
            raise WorkflowRefused(Refusal.PERMISSION)
        if token != workflow_token(locked):
            raise WorkflowRefused(Refusal.STALE)
        if locked.status not in PLANNABLE:
            raise WorkflowRefused(Refusal.STATUS)
        if publish_at is not None and publish_at <= timezone.now():
            raise WorkflowRefused(Refusal.DATE_NOT_AHEAD)
        with reversion.create_revision(atomic=False):
            reversion.set_user(actor)
            reversion.set_comment("planned publication" if publish_at else "removed planned publication")
            _store(locked, publish_at, actor if publish_at else None)
    return model._default_manager.get(pk=obj.pk)


def _store(locked, publish_at, actor) -> None:
    locked.publish_at = publish_at
    locked.publish_scheduled_by = actor
    # Without ``updated_at``: the content did not change.
    locked.save(update_fields=["publish_at", "publish_scheduled_by"])


@dataclass
class Outcome:
    published: list = field(default_factory=list)
    refused: list = field(default_factory=list)
    #: unexpected errors; these stay planned and are tried again
    failed: list = field(default_factory=list)


def due(model, now=None):
    """Approved in time and due. An approval after the date does not count, see
    ``EditorialWorkflowMixin.planned_date_missed``."""
    return model._default_manager.filter(
        status=EditorialWorkflowMixin.STATUS_APPROVED,
        publish_at__lte=now or timezone.now(),
        reviewed_at__lt=F("publish_at"),
    ).order_by("publish_at", "pk")


def publish_due() -> Outcome:
    """Publish everything that is due, each in a transaction of its own."""
    outcome = Outcome()
    for model in apps.get_models():
        # A proxy would list the rows of its concrete model a second time.
        if model._meta.proxy or not issubclass(model, EditorialWorkflowMixin) or is_retired(model):
            continue
        for pk in list(due(model).values_list("pk", flat=True)):
            label = f"{model._meta.label_lower} #{pk}"
            try:
                reason = _publish_one(model, pk)
            except Exception:
                logger.exception("Planned publication of %s failed", label)
                outcome.failed.append(label)
                continue
            if reason is None:
                outcome.published.append(label)
            elif reason:
                logger.warning("Planned publication of %s refused: %s", label, reason)
                outcome.refused.append(f"{label}: {reason}")
    return outcome


def _publish_one(model, pk) -> str | None:
    """``None`` when published, the reason when refused, ``""`` when there was
    nothing left to do because somebody else was faster."""
    with transaction.atomic():
        locked = due(model).select_for_update().filter(pk=pk).first()
        if locked is None:
            return ""
        actor = locked.publish_scheduled_by
        try:
            if actor is None:  # the account is gone
                raise WorkflowRefused(Refusal.PERMISSION)
            perform(locked, EditorialAction.PUBLISH, actor=actor, token=workflow_token(locked))
        except WorkflowRefused as refused:
            # Tried once: the author decides how to go on.
            notify_planned_publication_failed(locked, reason=refused.reason.value)
            _store(locked, None, None)
            return refused.reason.value
    return None
