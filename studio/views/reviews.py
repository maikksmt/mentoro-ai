"""The review workspace: read what was submitted, then decide."""
from __future__ import annotations

from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect

from core.editorial_actions import EditorialAction
from core.editorial_payload import build_editorial_payload, payload_from_live
from core.editorial_workflow import (
    Refusal,
    WorkflowRefused,
    needs_new_review,
    perform,
    workflow_token,
)
from studio.access import EditorialView
from studio.content_types import CONTENT_TYPES, get_content_type
from studio.documents import build_document, compare, languages_of
from studio.messages import REFUSED, done_message
from studio.queries import build_row, review_queue, review_rows
from studio.state import preferred_language


class ReviewView(EditorialView):
    nav = "reviews"

    def has_access(self) -> bool:
        return self.actor.is_editor


class ReviewQueueView(ReviewView):
    def get(self, request):
        type_key = request.GET.get("type", "")
        if type_key not in {spec.key for spec in CONTENT_TYPES}:
            type_key = ""
        return self.render(
            "reviews/queue.html",
            {
                "rows": review_rows(self.actor, type_key),
                "type_key": type_key,
                "content_types": CONTENT_TYPES,
            },
        )


class ReviewDetailView(ReviewView):
    """
    Read-only. Reachable only while the content is submitted *and* in this
    reviewer's queue; the moment it is decided, withdrawn or edited, the page
    is gone. It links to no preview, history or editor.
    """

    def submission(self, type_key, pk):
        self.spec = get_content_type(type_key)
        obj = review_queue(self.actor, self.spec).filter(pk=pk).select_related("author").first()
        if obj is None or not self.actor.can_read_submission(obj):
            return None
        return obj

    def get(self, request, type_key, pk, *, status=200, note="", note_error=""):
        obj = self.submission(type_key, pk)
        if obj is None:
            raise Http404
        payload = build_editorial_payload(obj)
        row = build_row(self.spec, obj)
        codes = languages_of(payload)
        language = preferred_language(
            codes, request.GET.get("content") or request.POST.get("content_language")
        )
        changes = None
        if row.is_public and obj.live_i18n:
            live = payload_from_live(obj)
            comparable = {name: value for name, value in payload.items() if name in live}
            changes = compare(
                build_document(live, language) if language in languages_of(live) else [],
                build_document(comparable, language),
            )
        return self.render(
            "reviews/detail.html",
            {
                "spec": self.spec,
                "obj": obj,
                "row": row,
                "languages": codes,
                "language": language,
                "document": build_document(payload, language),
                "changes": changes,
                "token": workflow_token(obj),
                "needs_new_review": needs_new_review(obj),
                "note": note,
                "note_error": note_error,
            },
            status=status,
        )

    def post(self, request, type_key, pk):
        try:
            action = {
                "approve": EditorialAction.APPROVE,
                "rework": EditorialAction.REQUEST_REWORK,
            }[request.POST.get("decision", "")]
        except KeyError:
            raise Http404 from None
        obj = self.submission(type_key, pk)
        if obj is None:
            # Typical double click or second reviewer: say so instead of 404.
            messages.info(request, REFUSED[Refusal.STALE])
            return redirect("studio:reviews")
        note = request.POST.get("note", "")[:5000]
        try:
            obj = perform(obj, action, actor=request.user, token=request.POST.get("token", ""), note=note)
        except WorkflowRefused as refused:
            return self.get(
                request, type_key, pk, status=409 if refused.reason == Refusal.STALE else 422,
                note=note, note_error=REFUSED[refused.reason],
            )
        messages.success(request, done_message(action, obj))
        return redirect("studio:reviews")
