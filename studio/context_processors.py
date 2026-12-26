from __future__ import annotations

from functools import cached_property

from core.authz import EditorialActor
from studio.queries import review_count, unread_count


class StudioNavigation:
    """What the site header and the Studio frame show about the current user.
    Everything is computed on first use, so public pages for ordinary visitors
    cost no query."""

    def __init__(self, user):
        self.actor = EditorialActor(user)

    @cached_property
    def has_access(self) -> bool:
        return self.actor.is_active and self.actor.has_studio_access

    @cached_property
    def has_role(self) -> bool:
        return self.actor.is_active and self.actor.has_role

    @cached_property
    def is_editor(self) -> bool:
        return self.actor.is_active and self.actor.is_editor

    @cached_property
    def review_count(self) -> int:
        return review_count(self.actor) if self.is_editor else 0

    @cached_property
    def unread_count(self) -> int:
        return unread_count(self.actor) if self.has_role else 0

    @cached_property
    def reference_links(self) -> list[str]:
        return [
            name
            for name, app_label, model in (
                ("tools", "catalog", "tool"),
                ("categories", "catalog", "category"),
                ("glossary", "glossary", "glossaryterm"),
                ("tags", "taggit", "tag"),
            )
            if self.actor.can_reference("view", app_label, model)
        ]

    @cached_property
    def has_admin_access(self) -> bool:
        from types import SimpleNamespace

        from django.contrib import admin

        return admin.site.has_permission(SimpleNamespace(user=self.actor.user))


def studio_navigation(request):
    return {"studio_nav": StudioNavigation(getattr(request, "user", None))}
