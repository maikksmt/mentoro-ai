"""
Creating, saving and deleting editorial content.

Every write to a guide, prompt, use case or comparison that is not a workflow
action runs through :func:`editing` or :func:`creating`. They hold what used to
be spread over ``ModelAdmin`` hooks:

* permission, checked on the locked row;
* "somebody else saved in the meantime" (:class:`ContentConflict`);
* the public page keeps showing what was published;
* editing something submitted, approved or published returns it to draft, so
  nothing unreviewed can reach the public page;
* exactly one revision per save, with user and comment - and none at all when
  nothing changed.

Usage::

    with editing(obj, actor=user, expected_token=token, comment="edited") as session:
        form = SomeForm(data, instance=session.obj)
        if form.is_valid():
            form.save()
        else:
            session.discard()
"""
from __future__ import annotations

import hashlib
from contextlib import contextmanager
from dataclasses import dataclass

import reversion
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils import timezone

from core.authz import EditorialActor
from core.editorial_payload import editorial_fingerprint
from core.live_structure import build_live_structure
from core.models.editorial import EditorialWorkflowMixin
from core.retired import refuse_retired
from core.review_binding import invalidate_editorial_review_state


class ContentConflict(Exception):
    """The stored content is not the version this edit was based on."""


class _Discarded(Exception):
    """Internal: roll the open transaction back without reporting an error."""


@dataclass
class EditSession:
    obj: object
    #: content really differs from before; set when the session closes
    changed: bool = False
    #: status before the edit
    previous_status: str = ""
    discarded: bool = False

    def discard(self) -> None:
        """Nothing is stored, e.g. because the form has errors."""
        self.discarded = True

    @property
    def returned_to_draft(self) -> bool:
        return self.changed and self.previous_status in ("review", "approved", "published")


def lock_content(model, pk):
    """The current row, locked for the rest of the transaction."""
    return model._default_manager.select_for_update().get(pk=pk)


def workflow_token(obj) -> str:
    """Identifies status, planned date *and* content a decision was based on. Repeating a
    submitted form, or deciding on an outdated page, no longer matches."""
    submitted = obj.submitted_for_review_at.isoformat() if obj.submitted_for_review_at else ""
    planned = obj.publish_at.isoformat() if obj.publish_at else ""
    basis = "|".join((obj.status, submitted, planned, editorial_fingerprint(obj)))
    return hashlib.sha256(basis.encode()).hexdigest()


def content_token(obj) -> str:
    """Identifies the stored content an editor page was opened with."""
    return editorial_fingerprint(obj)


@contextmanager
def editing(obj, *, actor, comment: str, expected_token: str | None = None):
    """
    Change one existing object. ``expected_token=None`` skips the conflict
    check; only pass that after the user explicitly chose to overwrite.
    """
    refuse_retired(obj)
    session = EditSession(obj=obj)
    try:
        with transaction.atomic():
            locked = lock_content(obj._meta.concrete_model, obj.pk)
            if not actor.has_perm("content.manage", locked):
                raise PermissionDenied
            before = editorial_fingerprint(locked)
            if expected_token is not None and expected_token != before:
                raise ContentConflict
            author_id = locked.author_id
            session.obj = locked
            session.previous_status = locked.status
            keep_public_version(locked)

            with reversion.create_revision(atomic=False):
                reversion.set_user(actor)
                reversion.set_comment(comment)
                yield session
                if session.discarded or editorial_fingerprint(locked) == before:
                    # Rolls back incidental writes too: no revision, no new
                    # `updated_at` for a save that changed nothing.
                    raise _Discarded
                if locked.author_id != author_id:
                    raise PermissionDenied("the author of existing content cannot be changed")
                session.changed = True
                return_to_draft(locked)
                # Fresh instance: the invalidation works on its own one.
                session.obj = lock_content(type(locked), locked.pk)
                reversion.add_to_revision(session.obj)
    except _Discarded:
        session.changed = False


@contextmanager
def creating(model, *, actor, comment: str = "created"):
    """Create one object. The author is always the acting user."""
    refuse_retired(model)
    if not actor.has_perm("content.create"):
        raise PermissionDenied
    session = EditSession(obj=model(author=actor))
    try:
        with transaction.atomic(), reversion.create_revision(atomic=False):
            reversion.set_user(actor)
            reversion.set_comment(comment)
            yield session
            if session.discarded:
                raise _Discarded
            if session.obj.author_id != actor.pk:
                raise PermissionDenied("content is always created under one's own account")
            session.changed = True
            reversion.add_to_revision(session.obj)
    except _Discarded:
        session.changed = False
        session.obj.pk = None


def keep_public_version(obj) -> None:
    """
    Freeze what visitors see right now, if nothing froze it yet.

    Content published before the snapshots existed is served from its current
    rows. The first edit would therefore change the public page at once; this
    writes the missing snapshots from those rows before the edit happens.
    """
    model = type(obj)
    if not model._default_manager.visible_on_site().filter(pk=obj.pk).exists():
        return
    values = {}
    if not obj.live_i18n:
        values["live_i18n"] = {
            row["language_code"]: {name: row[name] for name in model.LIVE_SNAPSHOT_FIELDS}
            for row in obj.translations.values("language_code", *model.LIVE_SNAPSHOT_FIELDS)
        }
    if obj.live_structure is None:
        values["live_structure"] = build_live_structure(
            obj, updated_at=obj.updated_at, keep_published_text=True
        )
    if hasattr(obj, "live_entries") and obj.live_entries is None:
        values["live_entries"] = obj.build_live_entries()
    if not obj.is_published:
        values["is_published"] = True
    if values:
        model._default_manager.filter(pk=obj.pk).update(**values)
        for name, value in values.items():
            setattr(obj, name, value)


def return_to_draft(obj) -> None:
    """Changed content needs a new review; the live version stays online."""
    status = obj.status
    if status in (EditorialWorkflowMixin.STATUS_REVIEW, EditorialWorkflowMixin.STATUS_APPROVED):
        invalidate_editorial_review_state(obj)
    elif status == EditorialWorkflowMixin.STATUS_PUBLISHED:
        obj._reopen_published_as_draft()
        obj.review_revision = None
        obj.approved_revision = None
        obj.review_payload_fingerprint = ""
        obj.save(
            update_fields=[
                "status", "review_revision", "approved_revision",
                "review_payload_fingerprint", "updated_at",
            ]
        )
    else:
        # A change in a section or relation alone does not touch the root row.
        type(obj)._default_manager.filter(pk=obj.pk).update(updated_at=timezone.now())


def withdraw_submission(obj, *, actor, expected_token: str) -> bool:
    """
    Author takes a submitted or approved version back into draft.

    ``expected_token`` is the workflow token of the page the decision was made
    on: a version approved or changed in the meantime is not taken back
    unseen.
    """
    with transaction.atomic():
        locked = lock_content(obj._meta.concrete_model, obj.pk)
        if not actor.has_perm("content.manage", locked):
            raise PermissionDenied
        if expected_token != workflow_token(locked):
            raise ContentConflict
        with reversion.create_revision(atomic=False):
            reversion.set_user(actor)
            reversion.set_comment("withdraw_submission")
            return invalidate_editorial_review_state(locked).changed


def delete_content(obj, *, actor, expected_token: str) -> None:
    """
    Hard delete, admins only, and only of what the confirmation page showed. A last complete revision is written first, so
    that even content without any history can be recovered.
    """
    with transaction.atomic():
        locked = lock_content(obj._meta.concrete_model, obj.pk)
        if not (EditorialActor(actor).is_admin and actor.has_perm("content.delete", locked)):
            raise PermissionDenied
        if expected_token != workflow_token(locked):
            raise ContentConflict
        with reversion.create_revision(atomic=False):
            reversion.set_user(actor)
            reversion.set_comment("deleted")
            reversion.add_to_revision(locked)
        locked.delete()
