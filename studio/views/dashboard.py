from __future__ import annotations

from django.contrib import messages
from django.db.models import Q
from django.http import Http404
from django.shortcuts import redirect
from django.utils.translation import get_language
from django.utils.translation import gettext as _

from core.editorial_notifications import acknowledge
from core.editorial_workflow import Refusal
from core.models import EditorialWorkflowNotification
from core.richtext.blueprints import BLUEPRINTS, CATEGORIES
from studio.access import EditorialView, StudioView
from studio.content_types import CONTENT_TYPES, content_type_for
from studio.messages import REFUSED
from studio.queries import (
    offered_notifications,
    recent_rows,
    review_count,
    review_rows,
    status_counts,
)
from studio.state import CONTENT_LANGUAGES, best_title


def feedback_entries(user, limit: int = 10):
    """Unread review results, each with a link if the content still exists."""
    entries = list(offered_notifications(user).select_related("actor", "content_type")[:limit])
    for entry in entries:
        model = entry.content_type.model_class()
        entry.spec = content_type_for(model)
        content = model._default_manager.filter(pk=entry.object_id, author=user).first()
        entry.exists = content is not None
        entry.title = best_title(content)[0] if content else entry.content_label
        entry.is_problem = entry.event_type != EditorialWorkflowNotification.REVIEW_APPROVED
        if entry.event_type == EditorialWorkflowNotification.PLANNED_PUBLICATION_FAILED:
            entry.note = REFUSED[Refusal(entry.note)]
    # What needs work comes before good news; newest first within both.
    return sorted(entries, key=lambda entry: not entry.is_problem)


class DashboardView(StudioView):
    nav = "dashboard"

    def get(self, request):
        if not self.actor.has_role:
            # Catalogue-only access: there is no personal content to show.
            return redirect("studio:tools")
        counts = status_counts(self.actor)
        reviews = review_rows(self.actor)[:5] if self.actor.is_editor else []
        return self.render(
            "dashboard.html",
            {
                "counts": counts,
                "is_newcomer": counts["total"] == 0,
                "recent": recent_rows(self.actor),
                "reviews": reviews,
                "review_total": review_count(self.actor),
                "feedback": feedback_entries(request.user),
                "content_types": CONTENT_TYPES,
            },
        )


class AcknowledgeNotificationsView(EditorialView):
    """Marks what was shown as read. A plain page view never does."""

    http_method_names = ("post",)

    def post(self, request):
        ids = [int(pk) for pk in request.POST.getlist("id")[:100] if pk.isascii() and pk.isdigit() and len(pk) < 19]
        if acknowledge(request.user, ids):
            messages.success(request, _("Feedback marked as read."))
        return redirect("studio:dashboard")


class HelpView(StudioView):
    nav = "help"

    def get(self, request):
        return self.render("help.html")


class LayoutExamplesView(StudioView):
    nav = "help"

    def get(self, request):
        groups = [
            (key, name, [blueprint for blueprint in BLUEPRINTS if blueprint.category == key])
            for key, name in CATEGORIES.items()
        ]
        return self.render("layout_examples.html", {"groups": groups, "language": get_language()})


class BlueprintPickerView(StudioView):
    """The library inside the editor's dialog, with example texts in the
    language of the content."""

    def get(self, request):
        language = request.GET.get("content")
        if language not in CONTENT_LANGUAGES:
            raise Http404
        return self.render(
            "blueprints/picker.html",
            {"blueprints": BLUEPRINTS, "categories": CATEGORIES.items(), "language": language},
        )


def authors():
    """Everybody who owns content, for the admin's author filter."""
    from django.contrib.auth import get_user_model

    owns = Q()
    for spec in CONTENT_TYPES:
        owns |= Q(**{f"{spec.model._meta.model_name}_author__isnull": False})
    return get_user_model().objects.filter(owns).distinct().order_by("first_name", "last_name", "username")
