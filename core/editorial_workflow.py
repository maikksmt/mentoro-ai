"""
One entry point for workflow actions requested by a person.

The primitives (``core.editorial_actions`` for all types, ``prompts.review_*``
for a prompt's submit/approve/publish) know how an action is executed. This
module adds what every request needs around them: the row lock, the check that
the page the person decided on is still current, and one vocabulary of refusal
reasons (:class:`Refusal`) instead of a dozen internal error codes.
"""
from __future__ import annotations

from enum import StrEnum

from django.db import IntegrityError, transaction
from django.db.models import Q

from core.authz import EditorialActor
from core.editorial_actions import (
    ACTION_PERMISSIONS,
    EditorialAction,
    EditorialActionError,
    apply_editorial_action,
)
from core.editorial_content import lock_content, workflow_token
from core.editorial_payload import build_editorial_payload
from core.retired import is_retired
from core.review_binding import (
    invalidate_editorial_review_state,
    validate_approved_binding,
    validate_review_binding,
)
from core.richtext.blueprints import has_placeholders, has_undescribed_images
from core.services import forget_public_inventory
from prompts.models import Prompt
from prompts.review_approval import PromptReviewApprovalError, approve_prompt_review
from prompts.review_publish import PromptReviewPublishError, publish_prompt_review
from prompts.review_submission import (
    PromptReviewSubmissionError,
    submit_prompt_for_review,
)


class Refusal(StrEnum):
    PERMISSION = "permission"
    STALE = "stale"
    STATUS = "status"
    CONTENT_CHANGED = "content_changed"
    REVIEW_UNPROVEN = "review_unproven"
    NOTE_REQUIRED = "note_required"
    INCOMPLETE = "incomplete"
    STARTER_CONFLICT = "starter_conflict"
    SLUG_CONFLICT = "slug_conflict"
    PLACEHOLDERS = "placeholders"
    IMAGE_DESCRIPTION = "image_description"
    RETIRED = "retired"
    DATE_NOT_AHEAD = "date_not_ahead"


class WorkflowRefused(Exception):
    """An ordinary "no", to be explained to the person. Faults propagate as
    their original exception instead."""

    def __init__(self, reason: Refusal):
        self.reason = reason
        super().__init__(reason.value)


#: Which actions make sense from which status. The state machine allows a few
#: more (submitting a published, unchanged version again, say); they are not
#: offered because they would only confuse.
_OFFERED = {
    "draft": (EditorialAction.SUBMIT_FOR_REVIEW, EditorialAction.ARCHIVE),
    "rework": (EditorialAction.SUBMIT_FOR_REVIEW, EditorialAction.ARCHIVE),
    "review": (EditorialAction.APPROVE, EditorialAction.REQUEST_REWORK),
    "approved": (EditorialAction.PUBLISH, EditorialAction.ARCHIVE),
    "published": (EditorialAction.ARCHIVE,),
    "archived": (EditorialAction.RESTORE_TO_DRAFT,),
}

#: Example texts and images of a blueprint, and images nobody described, must
#: not get any further than a draft. What is online already stays there.
_TOWARDS_VISITORS = (EditorialAction.SUBMIT_FOR_REVIEW, EditorialAction.APPROVE, EditorialAction.PUBLISH)

_REFUSALS = {
    "permission_denied": Refusal.PERMISSION,
    "status_not_eligible": Refusal.STATUS,
    "status_not_submittable": Refusal.STATUS,
    "status_not_approvable": Refusal.STATUS,
    "status_not_publishable": Refusal.STATUS,
    "content_changed": Refusal.CONTENT_CHANGED,
    "review_payload_changed": Refusal.CONTENT_CHANGED,
    "payload_changed_during_submission": Refusal.CONTENT_CHANGED,
    "payload_changed_during_approval": Refusal.CONTENT_CHANGED,
    # From before the binding existed, or its revision was purged.
    "review_unproven": Refusal.REVIEW_UNPROVEN,
    "review_binding_invalid": Refusal.REVIEW_UNPROVEN,
    "approved_binding_invalid": Refusal.REVIEW_UNPROVEN,
    "no_publishable_translation": Refusal.INCOMPLETE,
    "incomplete_translation": Refusal.INCOMPLETE,
}

_PROMPT_PRIMITIVES = {
    EditorialAction.SUBMIT_FOR_REVIEW: submit_prompt_for_review,
    EditorialAction.APPROVE: approve_prompt_review,
    EditorialAction.PUBLISH: publish_prompt_review,
}


def needs_new_review(obj) -> bool:
    """
    In review or approved, but without proof of which content that refers to.

    Such rows come from before the bindings existed. They are not converted:
    that would invent an approval. The way on is to submit them again (author)
    or to request rework (reviewer). :func:`unproven_reviews` lists them.
    """
    if obj._meta.concrete_model is Prompt:
        if obj.status == "review":
            return not validate_review_binding(obj).is_valid
        return obj.status == "approved" and not validate_approved_binding(obj).is_valid
    return obj.status == "approved" and not obj.review_payload_fingerprint


def unproven_reviews(model) -> list:
    rows = model._default_manager.filter(status__in=("review", "approved")).order_by("pk")
    return [obj for obj in rows if needs_new_review(obj)]


def available_actions(actor: EditorialActor, obj) -> tuple[EditorialAction, ...]:
    """What ``actor`` may do with ``obj`` right now. The primitives check
    again; this only decides which buttons exist."""
    offered = _OFFERED.get(obj.status, ())
    if needs_new_review(obj):
        again = (EditorialAction.SUBMIT_FOR_REVIEW,) if obj.status == "approved" else ()
        offered = (*again, *(a for a in offered if a not in (EditorialAction.PUBLISH, EditorialAction.APPROVE)))
    return tuple(
        action
        for action in offered
        if actor.user.has_perm(ACTION_PERMISSIONS[action], obj)
    )


def perform(obj, action: EditorialAction, *, actor, token: str, note: str = ""):
    """Run ``action`` and return the updated object, or raise
    :class:`WorkflowRefused`."""
    action = EditorialAction(action)
    if is_retired(obj):
        raise WorkflowRefused(Refusal.RETIRED)
    model = obj._meta.concrete_model
    note = note.strip()
    try:
        with transaction.atomic():
            locked = lock_content(model, obj.pk)
            if not actor.has_perm(ACTION_PERMISSIONS[action], locked):
                raise WorkflowRefused(Refusal.PERMISSION)
            if token != workflow_token(locked):
                raise WorkflowRefused(Refusal.STALE)
            if action == EditorialAction.REQUEST_REWORK and not note:
                raise WorkflowRefused(Refusal.NOTE_REQUIRED)
            if action == EditorialAction.SUBMIT_FOR_REVIEW and incomplete_languages(locked):
                raise WorkflowRefused(Refusal.INCOMPLETE)
            if action in _TOWARDS_VISITORS:
                payload = build_editorial_payload(locked)
                if has_placeholders(payload):
                    raise WorkflowRefused(Refusal.PLACEHOLDERS)
                if has_undescribed_images(payload):
                    raise WorkflowRefused(Refusal.IMAGE_DESCRIPTION)
            if action == EditorialAction.PUBLISH:
                if _starter_conflict(locked):
                    raise WorkflowRefused(Refusal.STARTER_CONFLICT)
                if _address_conflict(locked):
                    raise WorkflowRefused(Refusal.SLUG_CONFLICT)

            if (
                action == EditorialAction.SUBMIT_FOR_REVIEW
                and locked.status == "approved"
                and needs_new_review(locked)
            ):
                # Prompts are only submitted from draft. Part of the same
                # transaction, so nobody ever sees the state in between.
                invalidate_editorial_review_state(locked)
                locked = lock_content(model, obj.pk)

            primitive = _PROMPT_PRIMITIVES.get(action) if model is Prompt else None
            if primitive is not None:
                primitive(locked, actor=actor)
            else:
                # Without a note the previous feedback stays on record.
                apply_editorial_action(locked, action, actor=actor, note=note)
            if action in (EditorialAction.PUBLISH, EditorialAction.ARCHIVE):
                forget_public_inventory()
    except (
        EditorialActionError,
        PromptReviewSubmissionError,
        PromptReviewApprovalError,
        PromptReviewPublishError,
    ) as error:
        reason = _REFUSALS.get(str(error.code))
        if reason is None:
            raise
        raise WorkflowRefused(reason) from error
    except IntegrityError as error:
        if action != EditorialAction.PUBLISH:
            raise
        # Two constraints can still refuse a publish that raced another one.
        starter = "guide_single_published_starter" in str(error)
        raise WorkflowRefused(
            Refusal.STARTER_CONFLICT if starter else Refusal.SLUG_CONFLICT
        ) from error
    return model._default_manager.get(pk=obj.pk)


#: Without these a language version cannot be published in a usable way.
_REQUIRED_TEXT = ("title", "slug")


def incomplete_languages(obj) -> list[str]:
    """Existing language versions that lack a required field - publishing
    always publishes every stored language."""
    required = [
        name
        for name in (*_REQUIRED_TEXT, "persona")
        if name in obj._parler_meta.get_translated_fields()
    ]
    rows = obj.translations.order_by("language_code").values("language_code", *required)
    if not rows:
        return [""]
    return [
        row["language_code"] for row in rows if any(not (row[name] or "").strip() for name in required)
    ]


def _starter_conflict(obj) -> bool:
    """Another guide is the starter visitors see right now - also while its
    next version is being written."""
    if not getattr(obj, "is_starter", False):
        return False
    guides = type(obj)._default_manager.visible_on_site().exclude(pk=obj.pk)
    return guides.filter(guides.public_starter_q()).exists()


def _address_conflict(obj) -> bool:
    """Another published page answers at one of these addresses. The database
    only compares drafts; a published address can outlive its draft."""
    others = type(obj)._default_manager.visible_on_site().exclude(pk=obj.pk)
    taken = Q()
    for row in obj.translations.values("language_code", "slug"):
        prefix = f"live_i18n__{row['language_code']}"
        taken |= Q(**{f"{prefix}__slug": row["slug"]}) | Q(**{f"{prefix}__public_slug": row["slug"]})
    return bool(taken) and others.filter(taken).exists()
