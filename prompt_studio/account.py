"""
Projects in the account: the only place where the Prompt Studio accepts text.

Every answer is JSON, ``{"reason": …}`` when something is refused. Nothing works
for a user who has not switched the storage on, and nobody reaches the projects
of somebody else: every query starts from ``request.user``.
"""
from __future__ import annotations

import json
import uuid
from typing import Any

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import transaction
from django.db.models import Sum
from django.http import (
    Http404,
    HttpRequest,
    HttpResponse,
    HttpResponseBase,
    JsonResponse,
)
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views import View

from .encryption import Undecipherable, is_available
from .models import AccountStorage, StoredProject

FORMAT = "mentoroai-prompt-project"
MAX_PROJECTS = 100
#: Below Django's DATA_UPLOAD_MAX_MEMORY_SIZE of 2.5 MB
MAX_PROJECT_BYTES = 2_000_000
MAX_ACCOUNT_BYTES = 20_000_000
MODES = ("create", "improve")


MAX_LOCK_BYTES = 1_000
#: What reading a request can raise if it does not have the expected shape.
UNREADABLE = (ValueError, KeyError, TypeError, AttributeError, RecursionError)


def sealed_box(box: Any) -> dict[str, Any]:
    """Text sealed by the browser. Raises if it is anything else."""
    if not isinstance(box["iv"], str) or not isinstance(box["data"], str):
        raise TypeError
    return {"iv": box["iv"], "data": box["data"], "packed": box["packed"] is True}


def read_project(content: Any) -> tuple[dict[str, Any], str | None]:
    """The summary of a sent project and, if it is sealed, the id of the lock."""
    if "sealed" in content:
        sealed_box(content["sealed"])
        return {"sealed": sealed_box(content["summary"])}, content["lock"]
    name, mode = content["project"]["name"], content["project"]["mode"]
    if content["format"] != FORMAT or not isinstance(name, str) or mode not in MODES:
        raise ValueError
    return {"name": name, "mode": mode}, None


def storage_of(user: Any) -> AccountStorage | None:
    """The storage of a user who switched it on, if this server can store at all."""
    if not user.is_authenticated or not is_available():
        return None
    return AccountStorage.objects.filter(user=user).first()


def refusal(reason: str, status: int) -> JsonResponse:
    return JsonResponse({"reason": reason}, status=status)


class AccountView(View):
    storage: AccountStorage

    def dispatch(self, request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponseBase:
        if not request.user.is_authenticated:
            response: HttpResponseBase = refusal("signedout", 401)
        else:
            storage = storage_of(request.user)
            if storage is None:
                response = refusal("off", 403)
            else:
                self.storage = storage
                response = super().dispatch(request, *args, **kwargs)
        response["Cache-Control"] = "no-store"
        return response


class ProjectListView(AccountView):
    """What is stored, without the texts; deleting all of it."""

    http_method_names = ("get", "delete")

    def get(self, request: HttpRequest) -> HttpResponse:
        projects = []
        for project in self.storage.projects.defer("content"):
            entry = {"id": str(project.project_id), "revision": str(project.revision), "updated": project.updated_at.isoformat()}
            try:
                entry |= json.loads(project.read_summary())
            except Undecipherable:
                entry["damaged"] = True
            projects.append(entry)
        return JsonResponse({"lock": self.storage.lock, "projects": projects})

    def delete(self, request: HttpRequest) -> HttpResponse:
        """All projects and the extra password: the way out for who forgot it."""
        with transaction.atomic():
            AccountStorage.objects.select_for_update().filter(pk=self.storage.pk).update(lock=None)
            self.storage.projects.all().delete()
        return HttpResponse(status=204)


class LockView(AccountView):
    """
    The extra password. Only its test value comes here, never the password.

    From now on the browser seals every project before sending it. Projects that
    were there before are sealed one after the other, so both kinds can exist.
    """

    http_method_names = ("put", "delete")

    def put(self, request: HttpRequest) -> HttpResponse:
        try:
            lock = json.loads(request.body)
            clean = {"id": str(uuid.UUID(lock["id"])), "salt": lock["salt"], "iterations": lock["iterations"], "check": sealed_box(lock["check"])}
            valid = isinstance(clean["salt"], str) and type(clean["iterations"]) is int and len(json.dumps(clean)) < MAX_LOCK_BYTES
        except UNREADABLE:
            valid = False
        if not valid:
            return refusal("invalid", 400)
        if not AccountStorage.objects.filter(pk=self.storage.pk, lock__isnull=True).update(lock=clean):
            return refusal("locked", 409)
        return HttpResponse(status=204)

    def delete(self, request: HttpRequest) -> HttpResponse:
        with transaction.atomic():
            storage = AccountStorage.objects.select_for_update().filter(pk=self.storage.pk).first()
            if storage is None:
                return refusal("off", 403)
            # Without the lock nobody could open them again.
            if storage.projects.filter(sealed=True).exists():
                return refusal("sealed", 409)
            storage.lock = None
            storage.save(update_fields=["lock"])
        return HttpResponse(status=204)


class ProjectView(AccountView):
    http_method_names = ("get", "put", "delete")

    def get(self, request: HttpRequest, project_id: uuid.UUID) -> HttpResponse:
        project = self.storage.projects.filter(project_id=project_id).first()
        if project is None:
            return refusal("deleted", 404)
        try:
            content = json.loads(project.read_content())
        except Undecipherable:
            return refusal("damaged", 409)
        return JsonResponse({"revision": str(project.revision), "content": content})

    def put(self, request: HttpRequest, project_id: uuid.UUID) -> HttpResponse:
        """
        Store a project. ``previous`` is the revision the browser knows, or null,
        ``revision`` what it calls this state. It is chosen there, so that a browser
        that got no answer can tell its own state from one of another device.

        ``again`` says that the user asked for it; only then does a project
        return that was deleted elsewhere. ``unprotected`` says that the user is
        removing the extra password.
        """
        size = int(request.META.get("CONTENT_LENGTH") or 0)
        if size > MAX_PROJECT_BYTES:
            return refusal("toolarge", 413)
        try:
            data = json.loads(request.body)
            content = data["content"]
            previous = uuid.UUID(data["previous"]) if data["previous"] is not None else None
            revision = uuid.UUID(data["revision"])
            again, unprotected = data["again"] is True, data.get("unprotected") is True
            summary, lock = read_project(content)
            text = json.dumps(content, ensure_ascii=False)
            text.encode()  # Refuses halves of surrogate pairs.
            valid = True
        except UNREADABLE:
            valid = False
        if not valid:
            return refusal("invalid", 400)

        with transaction.atomic():
            # One after the other per account: limits and revisions hold with several tabs, too.
            storage = AccountStorage.objects.select_for_update().filter(pk=self.storage.pk).first()
            if storage is None:
                return refusal("off", 403)
            # A page opened before the password was chosen, removed or replaced.
            # Readable text beside a password only if the user is removing it.
            current = storage.lock["id"] if storage.lock else None
            if lock != current and not (lock is None and unprotected):
                return refusal("locked", 409)
            project = storage.projects.filter(project_id=project_id).first()
            if project is None:
                if previous and not again:
                    return refusal("deleted", 409)
                if storage.projects.count() >= MAX_PROJECTS:
                    return refusal("limit", 409)
                project = StoredProject(storage=storage, project_id=project_id)
            elif project.revision != previous:
                return refusal("conflict", 409)
            others = storage.projects.exclude(project_id=project_id).aggregate(total=Sum("size"))["total"] or 0
            if others + size > MAX_ACCOUNT_BYTES:
                return refusal("full", 409)
            # The same revision means the same content, now with or without the extra password.
            if project.revision != revision:
                project.updated_at = timezone.now()
            project.revision = revision
            project.size = size
            project.sealed = lock is not None
            project.write(summary=json.dumps(summary), content=text)
            project.save()
        return JsonResponse({"revision": str(project.revision), "updated": project.updated_at.isoformat()})

    def delete(self, request: HttpRequest, project_id: uuid.UUID) -> HttpResponse:
        """Only the ``revision`` the user decided about. Gone already is fine, too."""
        try:
            revision = uuid.UUID(request.GET.get("revision", ""))
        except ValueError:
            return refusal("invalid", 400)
        projects = self.storage.projects.filter(project_id=project_id)
        deleted, _models = projects.filter(revision=revision).delete()
        if not deleted and projects.exists():
            return refusal("conflict", 409)
        return HttpResponse(status=204)


class SettingsView(LoginRequiredMixin, View):
    """Switching the storage on and off, from the account page. Works without JavaScript."""

    http_method_names = ("post",)

    def post(self, request: HttpRequest) -> HttpResponse:
        action = request.POST.get("action")
        if action == "enable":
            if not is_available():
                raise Http404
            AccountStorage.objects.get_or_create(user=request.user)
            messages.success(request, _("You can now store projects of the Prompt Studio in your account."))
        # Possible without a key on the server, too: what is stored belongs to the user.
        elif action == "disable" and request.POST.get("confirm"):
            AccountStorage.objects.filter(user=request.user).delete()
            messages.success(request, _("The storage is switched off, and all projects in your account are deleted."))
        else:
            messages.error(request, _("Nothing was changed. Please confirm that the projects may be deleted."))
        return redirect(reverse("account_dashboard") + "#prompt-storage")
