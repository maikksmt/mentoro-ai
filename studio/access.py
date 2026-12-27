"""Who may enter the Studio, and how its responses must be treated."""
from __future__ import annotations

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import render, resolve_url
from django.utils.cache import patch_cache_control
from django.views import View

from core.authz import EditorialActor
from studio.content_types import get_content_type

ROBOTS = "noindex,nofollow"


class StudioView(View):
    """
    Base of every Studio endpoint.

    Anonymous visitors are sent to the login, signed-in users without an
    editorial role get a 403. Whether somebody may touch one *object* is
    decided per object; a foreign one answers 404, so an id never reveals
    whether something exists.
    """

    #: name of the highlighted navigation entry
    nav = ""

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path(), resolve_url("account_login"))
        self.actor = EditorialActor(request.user)
        if not self.has_access():
            raise PermissionDenied
        response = super().dispatch(request, *args, **kwargs)
        return private(response)

    def has_access(self) -> bool:
        return self.actor.has_studio_access

    def render(self, template: str, context: dict | None = None, *, status: int = 200):
        return render(
            self.request,
            f"studio/{template}",
            {"nav": self.nav, "actor": self.actor, **(context or {})},
            status=status,
        )


class EditorialView(StudioView):
    """For people with an editorial role (not catalogue-only users)."""

    def has_access(self) -> bool:
        return self.actor.has_role


class ContentObjectView(EditorialView):
    """Works on one object the actor may manage: ``self.spec``, ``self.obj``."""

    def setup(self, request, *args, **kwargs):
        super().setup(request, *args, **kwargs)
        self.spec = get_content_type(kwargs["type_key"])
        self.nav = self.spec.key

    def has_access(self) -> bool:
        if not super().has_access():
            return False
        self.obj = self.spec.model._default_manager.filter(pk=self.kwargs["pk"]).first()
        if self.obj is None or not self.request.user.has_perm("content.manage", self.obj):
            raise Http404
        return True


def private(response):
    """Internal page: never indexed, never kept by a shared or browser cache."""
    patch_cache_control(
        response, private=True, no_store=True, no_cache=True, must_revalidate=True, max_age=0
    )
    response["X-Robots-Tag"] = ROBOTS
    return response
