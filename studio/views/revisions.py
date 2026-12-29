"""Version history, restoring and recovering deleted content."""
from __future__ import annotations

from django.contrib import messages
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from core.editorial_content import ContentConflict, content_token
from core.editorial_payload import build_editorial_payload
from core.editorial_revisions import (
    deleted_version_for,
    deleted_versions,
    history,
    payload_from_version,
    recover_deleted,
    restore_version,
    unavailable_references,
    unrecorded_parts,
    version_for,
)
from studio.access import ContentObjectView, EditorialView
from studio.content_types import CONTENT_TYPES, get_content_type
from studio.documents import build_document, compare, languages_of
from studio.queries import build_row
from studio.state import CONTENT_LANGUAGES, preferred_language
from studio.views.content import editor_url

#: Revision comments are stable technical strings; this is how they read.
_EVENTS = (
    ("submit_for_review", gettext_lazy("Submitted for review")),
    ("request_rework", gettext_lazy("Rework requested")),
    ("approve", gettext_lazy("Approved")),
    ("Admin-Action: publish", gettext_lazy("Published")),
    ("planned publication", gettext_lazy("Publication planned")),
    ("removed planned publication", gettext_lazy("Planned publication removed")),
    ("withdraw_submission", gettext_lazy("Submission taken back")),
    ("archive", gettext_lazy("Archived")),
    ("saved before restoring", gettext_lazy("Saved before restoring")),
    ("saved before rollback", gettext_lazy("Draft saved before a technical rollback")),
    ("reset to the published", gettext_lazy("Reset to the published version")),
    ("saved before editing", gettext_lazy("State before the first recorded change")),
    ("restored version", gettext_lazy("Earlier version restored")),
    ("restore", gettext_lazy("Taken out of the archive")),
    ("recovered version", gettext_lazy("Recovered after deletion")),
    ("deleted translation", gettext_lazy("Language version removed")),
    ("deleted", gettext_lazy("Deleted")),
    ("created", gettext_lazy("Created")),
    ("imported", gettext_lazy("Imported")),
)


def event_label(comment: str):
    for prefix, label in _EVENTS:
        if comment.startswith(prefix):
            return label
    return gettext_lazy("Edited")


class HistoryView(ContentObjectView):
    def get(self, request, type_key, pk):
        page = Paginator(history(self.obj), 20).get_page(request.GET.get("page"))
        for version in page.object_list:
            version.event = event_label(version.revision.comment)
            version.url = reverse("studio:content_version", args=(type_key, pk, version.pk))
        return self.render(
            "content/history.html",
            {
                "page": page,
                "back_url": reverse("studio:content_edit", args=(type_key, pk)),
                "back_label": build_row(self.spec, self.obj).title,
                "lead": _("Every saved version. Open one to read it, compare it with the current draft or restore it."),
            },
        )


class VersionView(ContentObjectView):
    """One stored version: read it, compare it with now, restore it."""

    def version(self, version_id):
        version = version_for(self.obj, version_id)
        if version is None:
            raise Http404
        return version

    def get(self, request, type_key, pk, version_id):
        version = self.version(version_id)
        version.event = event_label(version.revision.comment)
        payload, current = payload_from_version(version), build_editorial_payload(self.obj)
        # What the old version did not record is not a difference to it.
        unrecorded = unrecorded_parts(payload, current)
        for name in unrecorded:
            current.pop(name, None)
        codes = languages_of(payload)
        language = preferred_language(codes, request.GET.get("content")) or CONTENT_LANGUAGES[0]
        document = build_document(payload, language)
        return self.render(
            "content/version.html",
            {
                "obj": self.obj,
                "back_url": reverse("studio:content_history", args=(type_key, pk)),
                "version": version,
                "languages": codes,
                "language": language,
                "document": document,
                "changes": compare(document, build_document(current, language)),
                "unrecorded": unrecorded,
                "unavailable": unavailable_references(payload),
                "later_languages": [code for code in languages_of(current) if code not in codes],
                "token": content_token(self.obj),
            },
        )

    def post(self, request, type_key, pk, version_id):
        try:
            session = restore_version(
                self.obj, self.version(version_id),
                actor=request.user, expected_token=request.POST.get("token", ""),
            )
        except ContentConflict:
            messages.error(request, _("Something changed since you opened this page. Please check the current state and try again."))
            return redirect("studio:content_version", type_key, pk, version_id)
        if session.changed:
            messages.success(request, _("The earlier version is your current draft now."))
        else:
            messages.info(request, _("This version is identical to the current draft."))
        language = preferred_language(session.obj.get_available_languages())
        return redirect(editor_url(self.spec, self.obj, language or CONTENT_LANGUAGES[0]))


class DeletedView(EditorialView):
    nav = "deleted"

    def get(self, request):
        entries = [
            {"spec": spec, "version": version, "title": _stored_title(version)}
            for spec in CONTENT_TYPES
            for version in deleted_versions(spec.model, self.actor)
        ]
        entries.sort(key=lambda entry: entry["version"].revision.date_created, reverse=True)
        page = Paginator(entries, 20).get_page(request.GET.get("page"))
        return self.render("content/deleted.html", {"page": page})


def _stored_title(version) -> str:
    rows = payload_from_version(version)["translations"]
    return next((row["title"] for row in rows if row["title"]), "") or _("Untitled")


class RecoverView(EditorialView):
    http_method_names = ("post",)

    def post(self, request, type_key, version_id):
        spec = get_content_type(type_key)
        version = deleted_version_for(spec.model, version_id)
        allowed = {candidate.pk for candidate in deleted_versions(spec.model, self.actor)}
        if version is None or version.pk not in allowed:
            raise Http404
        obj = recover_deleted(version, actor=request.user)
        messages.success(request, _("Recovered as a draft."))
        language = preferred_language(obj.get_available_languages())
        return redirect(editor_url(spec, obj, language or CONTENT_LANGUAGES[0]))
