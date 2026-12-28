"""Wording for workflow results and refusals, in one place."""
from __future__ import annotations

from django.utils import timezone
from django.utils.formats import date_format
from django.utils.translation import gettext_lazy as _

from core.editorial_actions import EditorialAction
from core.editorial_workflow import Refusal

DONE = {
    EditorialAction.SUBMIT_FOR_REVIEW: _("Submitted for review. You will see the result here in the Studio."),
    EditorialAction.APPROVE: _("Approved. The author can publish it now."),
    EditorialAction.REQUEST_REWORK: _("Sent back to the author with your feedback."),
    EditorialAction.PUBLISH: _("Published. It is online now."),
    EditorialAction.ARCHIVE: _("Archived. It is no longer online."),
    EditorialAction.RESTORE_TO_DRAFT: _("Back in your drafts."),
}


def done_message(action: EditorialAction, obj):
    if action == EditorialAction.APPROVE and obj.publish_at and not obj.planned_date_missed:
        return _("Approved. It goes online by itself on %(date)s.") % {"date": planned_date(obj)}
    return DONE[action]


def planned_date(obj) -> str:
    return date_format(timezone.localtime(obj.publish_at), "SHORT_DATETIME_FORMAT")


REFUSED = {
    Refusal.PERMISSION: _("You cannot do this with this content."),
    Refusal.STALE: _("Something changed since you opened this page. Please check the current state and try again."),
    Refusal.STATUS: _("That is not possible in the current state."),
    Refusal.CONTENT_CHANGED: _("The content no longer matches what was reviewed. It has to be submitted for review again."),
    Refusal.REVIEW_UNPROVEN: _("This was submitted before reviews recorded their exact content, so it has to be submitted for review again."),
    Refusal.NOTE_REQUIRED: _("Please explain what should be changed."),
    Refusal.INCOMPLETE: _("Every language version needs at least a title and all required details before it can be submitted."),
    Refusal.STARTER_CONFLICT: _("Another guide is already published as the starter guide. Remove the setting there first, or here."),
    Refusal.SLUG_CONFLICT: _("The web address is already used by another published page. Please change it."),
    Refusal.PLACEHOLDERS: _("Example texts or images from a blueprint are still in the content. Please replace or remove them first. “Next step” shows where they are."),
    Refusal.DATE_NOT_AHEAD: _("Please choose a date and time in the future."),
    Refusal.RETIRED: _("This type of content is no longer offered."),
    Refusal.IMAGE_DESCRIPTION: _("An image has no description. Please describe what it shows, or mark it as decorative if it adds no information. “Next step” shows where it is."),
}
