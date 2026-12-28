"""A date for the next publication: set it, review it, let it go online."""
from datetime import timedelta
from io import StringIO
from unittest import mock

from django.core.management import CommandError, call_command
from django.db import models
from django.utils import timezone

from core import editorial_schedule
from core.editorial_revisions import history
from core.editorial_schedule import plan_publication
from core.editorial_workflow import Refusal, WorkflowRefused, workflow_token
from core.models import EditorialWorkflowNotification as Notification
from guides.models import Guide
from studio.queries import offered_notifications
from studio.tests.helpers import (
    APPROVE,
    ARCHIVE,
    MODELS,
    PUBLISH,
    SUBMIT,
    act,
    decide,
    edit,
    form_data,
    fresh,
    make_content,
    make_published,
    make_stored_comparison,
    make_submitted,
    press,
    public_url,
    url_for,
)
from studio.tests.test_workflow import WorkflowTestCase


def ahead(**delta):
    return timezone.now() + timedelta(**(delta or {"days": 2}))


def plan(obj, date, person):
    return plan_publication(fresh(obj), date, actor=person, token=workflow_token(fresh(obj)))


def pass_time(obj, **delta):
    """Move everything about the plan into the past instead of the clock."""
    delta = timedelta(**(delta or {"days": 3}))
    fields = {name: models.F(name) - delta for name in ("publish_at", "reviewed_at")}
    type(obj)._default_manager.filter(pk=obj.pk).update(**fields)


def run():
    out = StringIO()
    call_command("publish_scheduled", stdout=out)
    return out.getvalue()


class PlannedPublicationTests(WorkflowTestCase):
    def approved(self, key="guides", **kwargs):
        return act(make_submitted(key, self.author, **kwargs), (APPROVE, self.editor))

    def test_approved_content_goes_online_at_its_date_and_not_before(self):
        for key in MODELS:
            with self.subTest(type=key):
                obj = self.approved(key, languages=("en", "de"))
                plan(obj, ahead(), self.author)
                self.assertEqual(run(), "")
                self.assertEqual(self.client.get(public_url(obj)).status_code, 404)
                pass_time(obj)
                before = timezone.now()
                self.assertIn(f"#{obj.pk}", run())
                obj = fresh(obj)
                self.assertEqual((obj.status, obj.is_published), ("published", True))
                self.assertIsNone(obj.publish_at)
                self.assertIsNone(obj.publish_scheduled_by)
                self.assertGreaterEqual(obj.published_at, before)
                self.assertEqual(history(obj).first().revision.user, self.author)
                for language in ("en", "de"):
                    self.assertEqual(self.client.get(public_url(obj, language)).status_code, 200)
                self.assertEqual(run(), "")

    def test_next_version_of_published_content_waits_while_the_old_one_stays_online(self):
        for key in MODELS:
            with self.subTest(type=key):
                obj = make_published(key, self.author, self.editor)
                url = public_url(obj)
                edit(self.as_author, obj, title="Second title")
                plan(obj, ahead(), self.author)
                act(obj, (SUBMIT, self.author), (APPROVE, self.editor))
                run()
                self.assertNotContains(self.client.get(url), "Second title")
                pass_time(obj)
                run()
                self.assertContains(self.client.get(url), "Second title")

    def test_a_date_does_not_replace_the_review(self):
        for obj in (make_content("guides", self.author), make_submitted("prompts", self.author)):
            plan(obj, ahead(), self.author)
            pass_time(obj)
            self.assertEqual(run(), "")
            self.assertFalse(fresh(obj).is_published)

    def test_an_approval_after_the_date_does_not_publish(self):
        obj = make_submitted("guides", self.author)
        plan(obj, ahead(), self.author)
        pass_time(obj)
        decide(self.as_editor, obj, "approve")
        self.assertEqual(run(), "")
        self.assertEqual(fresh(obj).status, "approved")
        self.assertTrue(fresh(obj).planned_date_missed)
        self.assertContains(self.as_author.get(url_for("content_edit", obj)), "passed before the approval")
        plan(obj, ahead(), self.author)
        self.assertFalse(fresh(obj).planned_date_missed)

    def test_an_edit_after_the_approval_holds_the_content_back(self):
        obj = self.approved()
        plan(obj, ahead(), self.author)
        edit(self.as_author, obj, title="Changed")
        pass_time(obj)
        run()
        self.assertEqual(fresh(obj).status, "draft")
        self.assertIsNotNone(fresh(obj).publish_at)

    def test_planning_changes_neither_approval_nor_content_and_is_in_the_history(self):
        for key in MODELS:
            with self.subTest(type=key):
                obj = self.approved(key)
                before = history(obj).count()
                planned = plan(obj, ahead(), self.author)
                self.assertEqual((planned.status, planned.updated_at), ("approved", obj.updated_at))
                self.assertEqual(history(obj).count(), before + 1)
                self.assertContains(self.as_author.get(url_for("content_history", obj)), "Publication planned")
                self.assertEqual(act(planned, (PUBLISH, self.author)).publish_at, None)

    def test_archiving_removes_the_date(self):
        obj = self.approved()
        plan(obj, ahead(), self.author)
        obj = act(obj, (ARCHIVE, self.author))
        self.assertIsNone(obj.publish_at)

    def test_refusals(self):
        obj = self.approved()
        cases = (
            (Refusal.DATE_NOT_AHEAD, obj, ahead(minutes=-1), self.author),
            (Refusal.PERMISSION, obj, ahead(), self.editor),
            (Refusal.PERMISSION, obj, ahead(), self.other_author),
            (Refusal.STATUS, make_published("guides", self.author, self.editor), ahead(), self.author),
            (Refusal.RETIRED, make_stored_comparison(self.author), ahead(), self.admin),
        )
        for reason, content, date, person in cases:
            with self.subTest(reason=reason, person=person), self.assertRaises(WorkflowRefused) as caught:
                plan(content, date, person)
            self.assertEqual(caught.exception.reason, reason)

    def test_a_changed_date_makes_an_open_review_page_outdated(self):
        obj = make_submitted("guides", self.author)
        page = form_data(self.as_editor.get(url_for("review", obj)), "decision")
        plan(obj, ahead(), self.author)
        response = self.as_editor.post(url_for("review", obj), {**page, "decision": "approve"})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(fresh(obj).status, "review")


class RefusedAtTheDateTests(WorkflowTestCase):
    def planned(self, key="guides", by=None, **kwargs):
        obj = act(make_submitted(key, self.author, **kwargs), (APPROVE, self.editor))
        plan(obj, ahead(), by or self.author)
        pass_time(obj)
        return obj

    def test_the_author_is_told_why_and_it_is_not_tried_again(self):
        online = make_published("guides", self.author, self.editor)
        obj = self.planned()
        Guide.objects.filter(pk=online.pk).update(live_i18n={"en": {
            **online.live_i18n["en"], "slug": obj.translations.get().slug}})
        self.assertIn("slug_conflict", run())
        self.assertEqual((fresh(obj).status, fresh(obj).publish_at), ("approved", None))
        self.assertEqual(run(), "")
        page = self.as_author.get("/en/studio/")
        self.assertContains(page, "Not published as planned")
        self.assertContains(page, "already used by another published page")
        plan(obj, ahead(), self.author)
        self.assertFalse(offered_notifications(self.author).filter(
            event_type=Notification.PLANNED_PUBLICATION_FAILED).exists())

    def test_whoever_planned_it_must_still_be_allowed_to_publish(self):
        lost_role, gone = self.planned(), self.planned("prompts", by=self.admin)
        self.author.groups.clear()
        self.admin.delete()
        run()
        for obj in (lost_role, gone):
            self.assertEqual(fresh(obj).status, "approved")
            self.assertTrue(Notification.objects.filter(
                object_id=obj.pk, event_type=Notification.PLANNED_PUBLICATION_FAILED, note="permission").exists())

    def test_an_error_stops_only_the_content_it_belongs_to(self):
        broken, fine = self.planned(), self.planned("prompts")
        perform = editorial_schedule.perform

        def failing(obj, *args, **kwargs):
            if obj.pk == broken.pk and type(obj) is type(broken):
                raise RuntimeError("broken")
            return perform(obj, *args, **kwargs)

        with mock.patch.object(editorial_schedule, "perform", failing), self.assertLogs(
            "core.editorial_schedule", "ERROR"
        ), self.assertRaises(CommandError):
            run()
        self.assertEqual(fresh(fine).status, "published")
        self.assertIsNotNone(fresh(broken).publish_at)
        run()
        self.assertEqual(fresh(broken).status, "published")


class PlanningInTheStudioTests(WorkflowTestCase):
    def send(self, obj, action="plan", client=None, **data):
        client = client or self.as_author
        page = client.get(url_for("content_edit", obj))
        return client.post(url_for("content_action", obj, action), {**form_data(page, "plan-form"), **data}, follow=True)

    def test_set_change_and_remove(self):
        for key in MODELS:
            with self.subTest(type=key):
                obj = act(make_submitted(key, self.author), (APPROVE, self.editor))
                page = self.send(obj, publish_at="2099-01-02T09:30")
                self.assertContains(page, "goes online by itself on 01/02/2099 9:30 a.m.")
                self.assertContains(page, 'value="2099-01-02T09:30"')
                stored = fresh(obj)
                self.assertEqual(stored.publish_at.isoformat(), "2099-01-02T08:30:00+00:00")
                self.assertEqual(stored.publish_scheduled_by, self.author)
                self.send(obj, publish_at="2099-07-02T09:30")
                self.assertEqual(fresh(obj).publish_at.isoformat(), "2099-07-02T07:30:00+00:00")
                self.send(obj, "unplan")
                self.assertIsNone(fresh(obj).publish_at)

    def test_invalid_input_changes_nothing(self):
        obj = make_content("guides", self.author)
        for value in ("", "tomorrow", "2020-01-01T10:00", "0001-01-01T00:00", "2099-03-29T02:30"):
            with self.subTest(value=value):
                self.assertContains(self.send(obj, publish_at=value), "alert-error")
                self.assertIsNone(fresh(obj).publish_at)

    def test_no_date_where_there_is_no_next_version(self):
        page = self.as_author.get(url_for("content_edit", make_published("guides", self.author, self.editor)))
        self.assertNotContains(page, "plan-form")
        self.assertNotContains(self.as_author.get("/en/studio/content/guides/new/"), "plan-form")

    def test_reviewer_list_and_filter_show_the_date(self):
        obj = make_submitted("guides", self.author, title="With date")
        make_submitted("guides", self.author, title="Without date")
        self.send(obj, publish_at="2099-01-02T09:30")
        self.assertContains(self.as_editor.get(url_for("review", obj)), "After approval, it goes online by itself on 01/02/2099")
        listed = self.as_author.get("/en/studio/content/?online=planned")
        self.assertContains(listed, "Planned: 01/02/2099")
        self.assertNotContains(listed, "Without date")
        decide(self.as_editor, obj, "approve")
        self.assertContains(self.as_editor.get("/en/studio/reviews/"), "Approved. It goes online by itself on")

    def test_a_date_nobody_carried_out_is_visible(self):
        obj = act(make_submitted("guides", self.author), (APPROVE, self.editor))
        plan(obj, ahead(), self.author)
        pass_time(obj)
        self.assertContains(self.as_author.get(url_for("content_edit", obj)), "automatic publishing did not run")
        press(self.as_author, obj, PUBLISH)
        self.assertEqual(fresh(obj).status, "published")
