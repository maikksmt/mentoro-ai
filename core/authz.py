"""
The one place that decides who may do what with editorial content.

Every surface - the MentoroAI Studio views, the workflow primitives and the
revision services - asks this module. Nothing here renders, saves or
transitions anything.

Role contract (``docs/BETA12_EDITORIAL_SECURITY_PLAN.md`` section 2)
-------------------------------------------------------------------
Effective rights derive from **role + ownership + content status + the concrete
action**. ``is_staff`` appears nowhere in this module on purpose: it is only
the technical gateway into the Django Admin and confers no content rights.

* **Author** (group) - full rights on own content, no access to foreign content.
* **Editor** (group) - the same on own content; on foreign content strictly
  reading what was submitted, approving it and requesting rework.
* **Admin** (group) and **superuser** - full rights on all content, hard delete
  included.

Owning a row is not enough on its own: somebody whose editorial role was
withdrawn loses access to the content they once wrote.

Catalogue, glossary and category entries have no owner and no workflow. They
keep being governed by Django's ordinary model permissions, exactly as they
were in the admin, so moving them into the Studio widens nobody's rights.
"""
from __future__ import annotations

from functools import cached_property

import rules
from django.conf import settings


def author_group_names() -> list[str]:
    return list(getattr(settings, "AUTHOR_GROUP_NAMES", ["Author"]))


def editor_group_names() -> list[str]:
    """Groups with *review* rights. The business admin group is listed
    separately, see :func:`admin_group_names` - the two are never merged."""
    admins = set(admin_group_names())
    return [
        name
        for name in getattr(settings, "EDITOR_GROUP_NAMES", ["Editor"])
        if name not in admins
    ]


def admin_group_names() -> list[str]:
    return list(getattr(settings, "ADMIN_GROUP_NAMES", ["Admin"]))


#: Models without owner or workflow that the Studio manages through Django's
#: model permissions: ``(app_label, model_name)``.
REFERENCE_MODELS: tuple[tuple[str, str], ...] = (
    ("catalog", "tool"),
    ("catalog", "category"),
    ("glossary", "glossaryterm"),
)


class EditorialActor:
    """
    A user's editorial roles, resolved with a single query.

    Build one per request (or per check) and ask it about any number of
    objects. It deliberately caches nothing on the user instance itself, so a
    role change is effective on the very next request.
    """

    def __init__(self, user):
        self.user = user

    @cached_property
    def _groups(self) -> frozenset[str]:
        if not self.is_active:
            return frozenset()
        return frozenset(self.user.groups.values_list("name", flat=True))

    @property
    def is_active(self) -> bool:
        user = self.user
        return bool(
            user is not None
            and getattr(user, "is_authenticated", False)
            and getattr(user, "is_active", False)
        )

    # --- roles ---------------------------------------------------------

    @cached_property
    def is_admin(self) -> bool:
        return self.is_active and (
            self.user.is_superuser or bool(self._groups & set(admin_group_names()))
        )

    @cached_property
    def is_editor(self) -> bool:
        """Review rights. True for the business admin role as well."""
        return self.is_admin or bool(self._groups & set(editor_group_names()))

    @cached_property
    def has_role(self) -> bool:
        """Any editorial role at all: may own and create content."""
        return self.is_editor or bool(self._groups & set(author_group_names()))

    def owns(self, obj) -> bool:
        return self.is_active and getattr(obj, "author_id", None) == self.user.pk

    # --- editorial content ----------------------------------------------

    def can_manage(self, obj) -> bool:
        """See, edit, preview, compare, restore revisions, submit, publish,
        archive - everything an owner may do with their own content."""
        return self.is_admin or (self.has_role and self.owns(obj))

    def can_review(self, obj) -> bool:
        """Approve or request rework. Nobody but an admin decides on their
        own content."""
        return self.is_admin or (self.is_editor and not self.owns(obj))

    def can_read_submission(self, obj) -> bool:
        """Read the submitted state - only while it actually is in review."""
        return getattr(obj, "status", None) == "review" and self.can_review(obj)

    def can_delete(self, obj) -> bool:
        return self.is_admin

    # --- reference data (catalogue, glossary, categories) ----------------

    def can_reference(self, action: str, app_label: str, model_name: str) -> bool:
        """``action`` is one of ``view``/``add``/``change``/``delete``."""
        if not self.is_active:
            return False
        if self.is_admin:
            return True
        has_perm = self.user.has_perm
        if action == "view":
            return any(
                has_perm(f"{app_label}.{verb}_{model_name}") for verb in ("view", "change")
            )
        return has_perm(f"{app_label}.{action}_{model_name}")

    @cached_property
    def manages_reference_data(self) -> bool:
        return any(self.can_reference("view", app, model) for app, model in REFERENCE_MODELS)

    @cached_property
    def has_studio_access(self) -> bool:
        return self.has_role or self.manages_reference_data


def _actor(user) -> EditorialActor:
    return EditorialActor(user)


@rules.predicate
def can_manage_content(user, obj):
    return obj is not None and _actor(user).can_manage(obj)


@rules.predicate
def can_review_content(user, obj):
    return obj is not None and _actor(user).can_review(obj)


@rules.predicate
def can_delete_content(user, obj):
    return _actor(user).can_delete(obj)


@rules.predicate
def can_create_content(user, obj=None):
    return _actor(user).has_role


# Author/Editor on own content, Admin on all: create, read, edit, preview,
# compare, history and restore.
rules.add_perm("content.create", can_create_content)
rules.add_perm("content.manage", can_manage_content)

# Draft/Rework/Approved/Published -> Review
rules.add_perm("content.submit_for_review", can_manage_content)

# Review -> Rework / Approved. No self-approval for Author and Editor.
rules.add_perm("content.request_rework", can_review_content)
rules.add_perm("content.approve", can_review_content)

# Approved -> Published: the author publishes, never the reviewing editor.
rules.add_perm("content.publish", can_manage_content)

# Soft delete and its reversal
rules.add_perm("content.archive", can_manage_content)
rules.add_perm("content.restore", can_manage_content)

# Hard delete: business admin and superuser only
rules.add_perm("content.delete", can_delete_content)
