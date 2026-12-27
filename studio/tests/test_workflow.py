"""Submit, review, publish, archive - and who is told about it."""
import re
import threading
from io import StringIO

from django.contrib.contenttypes.models import ContentType
from django.core.management import call_command
from django.db import connection
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import translation

from core.editorial_revisions import history
from core.editorial_workflow import Refusal, WorkflowRefused, perform, workflow_token
from core.models import EditorialWorkflowNotification as Notification
from studio.tests.helpers import (
    APPROVE,
    ARCHIVE,
    MODELS,
    PUBLISH,
    RESTORE,
    REWORK,
    SUBMIT,
    act,
    add_text,
    decide,
    edit,
    form_data,
    fresh,
    make_content,
    make_people,
    make_published,
    make_submitted,
    make_tool,
    make_user,
    press,
    public_url,
    signed_in,
    url_for,
)


class WorkflowTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        make_people(cls)

    def setUp(self):
        translation.activate("en")
        self.as_author = signed_in(self.author)
        self.as_editor = signed_in(self.editor)

    def refused(self, reason, obj, action, actor, **kwargs):
        kwargs.setdefault("token", workflow_token(fresh(obj)))
        with self.assertRaises(WorkflowRefused) as caught:
            perform(obj, action, actor=actor, **kwargs)
        self.assertEqual(caught.exception.reason, reason)


class FullCycleTests(WorkflowTestCase):
    def test_from_draft_to_public_page_through_the_studio(self):
        for key in MODELS:
            with self.subTest(type=key):
                obj = make_content(key, self.author, languages=("en", "de"))
                url = f"{url_for('content_edit', obj)}?content=en"
                self.as_author.post(url, {**form_data(self.as_author.get(url)), "text-title": "Final", "then": "submit"})
                self.assertEqual(fresh(obj).status, "review")
                decide(self.as_editor, obj, "rework", "Please shorten it.")
                self.assertEqual((fresh(obj).status, fresh(obj).review_note), ("rework", "Please shorten it."))
                self.assertContains(self.as_author.get(url), "Please shorten it.")
                edit(self.as_author, obj, title="Shorter")
                press(self.as_author, obj, SUBMIT)
                decide(self.as_editor, obj, "approve")
                self.assertEqual(fresh(obj).status, "approved")
                self.assertEqual(self.client.get(public_url(obj)).status_code, 404)
                press(self.as_author, obj, PUBLISH)
                obj = fresh(obj)
                self.assertEqual((obj.status, obj.is_published, obj.author), ("published", True, self.author))
                self.assertEqual(set(obj.live_i18n), {"en", "de"})
                self.assertEqual(obj.live_i18n["en"]["title"], "Shorter")
                for language in ("en", "de"):
                    self.assertEqual(self.client.get(public_url(obj, language)).status_code, 200)

    def test_every_step_leaves_exactly_one_revision(self):
        for key in MODELS:
            obj = make_content(key, self.author)
            for action, person, note in (
                (SUBMIT, self.author, ""), (REWORK, self.editor, "x"), (SUBMIT, self.author, ""),
                (APPROVE, self.editor, ""), (PUBLISH, self.author, ""), (ARCHIVE, self.author, ""), (RESTORE, self.author, ""),
            ):
                before = history(obj).count()
                act(obj, (action, person, note))
                with self.subTest(type=key, action=action):
                    self.assertEqual(history(obj).count(), before + 1)
                    self.assertEqual(history(obj).first().revision.user, person)

    def test_archive_takes_it_offline_and_restore_does_not_bring_it_back_online(self):
        for key in MODELS:
            obj = make_published(key, self.author, self.editor)
            public = public_url(obj)
            with self.subTest(type=key):
                press(self.as_author, obj, ARCHIVE)
                self.assertEqual(self.client.get(public).status_code, 404)
                press(self.as_author, obj, RESTORE)
                self.assertEqual(fresh(obj).status, "draft")
                self.assertEqual(self.client.get(public).status_code, 404)


class ReviewTests(WorkflowTestCase):
    def test_review_page_shows_exactly_what_was_submitted(self):
        obj = make_submitted("guides", self.author, languages=("en", "de"))
        page = self.as_editor.get(url_for("review", obj))
        for text in ("First title en", "Body en", "Section 1 en", "Section 2 en", "Link 1 en", "https://example.com/"):
            self.assertContains(page, text)
        self.assertNotContains(page, "Body de")
        self.assertContains(self.as_editor.get(url_for("review", obj) + "?content=de"), "Body de")
        comparison = make_submitted("comparisons", self.author, tools=[make_tool("Compared tool")])
        page = self.as_editor.get(url_for("review", comparison))
        self.assertContains(page, "Compared tool")
        self.assertContains(page, "Label 0 en")

    def test_reviewer_cannot_change_anything(self):
        obj = make_submitted("prompts", self.author)
        page = self.as_editor.get(url_for("review", obj))
        self.assertEqual(set(form_data(page, "decision")), {"csrfmiddlewaretoken", "token", "content_language", "note"})
        self.assertNotContains(page, url_for("content_edit", obj))
        self.as_editor.post(url_for("review", obj), {
            **form_data(page, "decision"), "decision": "approve", "text-title": "Mine now", "author": self.editor.pk,
        })
        after = fresh(obj)
        self.assertEqual((str(after), after.author, after.status), ("First title en", self.author, "approved"))

    def test_rework_needs_a_reason_and_keeps_the_page(self):
        obj = make_submitted("usecases", self.author)
        response = decide(self.as_editor, obj, "rework", "   ")
        self.assertEqual(response.status_code, 422)
        self.assertEqual(fresh(obj).status, "review")
        self.refused(Refusal.NOTE_REQUIRED, obj, REWORK, self.editor, note=" \n")

    def test_nobody_but_an_admin_decides_on_their_own_content(self):
        for key in MODELS:
            obj = make_submitted(key, self.editor)
            with self.subTest(type=key):
                self.assertNotContains(self.as_editor.get(reverse("studio:reviews")), url_for("review", obj))
                self.assertEqual(self.as_editor.get(url_for("review", obj)).status_code, 404)
                press(self.as_editor, obj, APPROVE)
                self.assertEqual(fresh(obj).status, "review")
                for action in (APPROVE, REWORK):
                    self.refused(Refusal.PERMISSION, obj, action, self.editor, note="x")
            mine = make_submitted(key, self.admin)
            press(signed_in(self.admin), mine, APPROVE)
            self.assertEqual(fresh(mine).status, "approved")

    def test_authors_never_decide(self):
        obj = make_submitted("guides", self.author)
        for person in (self.author, self.other_author):
            for action in (APPROVE, REWORK):
                self.refused(Refusal.PERMISSION, obj, action, person, note="x")

    def test_second_decision_is_refused(self):
        obj = make_submitted("comparisons", self.author)
        page = self.as_editor.get(url_for("review", obj))
        data = form_data(page, "decision")
        self.as_editor.post(url_for("review", obj), {**data, "decision": "rework", "note": "First"})
        second = signed_in(self.admin).post(url_for("review", obj), {**data, "decision": "approve"}, follow=True)
        self.assertEqual(fresh(obj).status, "rework")
        self.assertContains(second, "Something changed")
        self.assertEqual(Notification.objects.count(), 1)

    def test_decision_on_an_outdated_page_is_refused(self):
        """Edited and resubmitted while the reviewer was still reading."""
        for key in MODELS:
            obj = make_submitted(key, self.author)
            data = form_data(self.as_editor.get(url_for("review", obj)), "decision")
            edit(self.as_author, obj, body="<p>Swapped</p>")
            act(obj, (SUBMIT, self.author))
            with self.subTest(type=key):
                response = self.as_editor.post(url_for("review", obj), {**data, "decision": "approve"})
                self.assertEqual(response.status_code, 409)
                self.assertContains(response, "Swapped", status_code=409)
                self.assertEqual(fresh(obj).status, "review")

    def test_content_changed_behind_the_workflow_cannot_be_approved_or_published(self):
        """A write that bypasses the editor (script, shell) breaks the seal."""
        def tamper(obj):
            obj.translations.update(body="<p>Unreviewed</p>")

        for key in MODELS:
            with self.subTest(type=key):
                submitted = make_submitted(key, self.author)
                tamper(submitted)
                self.refused(Refusal.CONTENT_CHANGED, submitted, APPROVE, self.editor)
                approved = act(make_submitted(key, self.author), (APPROVE, self.editor))
                tamper(approved)
                self.refused(Refusal.CONTENT_CHANGED, approved, PUBLISH, self.author)
                self.assertFalse(fresh(approved).is_published)

    def test_nested_rows_are_part_of_what_was_approved(self):
        guide = act(make_submitted("guides", self.author), (APPROVE, self.editor))
        guide.sections.first().items.update(url="https://evil.example/")
        self.refused(Refusal.CONTENT_CHANGED, guide, PUBLISH, self.author)
        comparison = act(make_submitted("comparisons", self.author), (APPROVE, self.editor))
        comparison.tool_entries.first().delete()
        self.refused(Refusal.CONTENT_CHANGED, comparison, PUBLISH, self.author)

    def test_queue_and_badge_agree_and_leave_out_own_content(self):
        for key in MODELS:
            make_submitted(key, self.author)
        make_submitted("guides", self.editor)
        make_content("guides", self.author)
        page = self.as_editor.get(reverse("studio:reviews"))
        self.assertContains(page, 'data-count="4"')
        self.assertEqual(len(re.findall(r'href="/en/studio/reviews/\w+/\d+/"', page.content.decode())), 4)

    def test_update_shows_what_changes_for_visitors(self):
        obj = make_published("prompts", self.author, self.editor)
        edit(self.as_author, obj, title="Renamed prompt")
        act(obj, (SUBMIT, self.author))
        page = self.as_editor.get(url_for("review", obj))
        self.assertContains(page, "Changes since the last publication")
        self.assertContains(page, "<ins>")


class RefusalTests(WorkflowTestCase):
    def test_actions_outside_their_status_are_refused(self):
        draft = make_content("guides", self.author)
        self.refused(Refusal.STATUS, draft, PUBLISH, self.author)
        self.refused(Refusal.STATUS, draft, APPROVE, self.admin)
        self.refused(Refusal.STATUS, draft, RESTORE, self.author)
        self.refused(Refusal.STATUS, make_content("prompts", self.author), PUBLISH, self.author)

    def test_repeated_click_does_nothing_twice(self):
        obj = make_content("usecases", self.author)
        data = form_data(self.as_author.get(url_for("content_edit", obj)), "workflow-form")
        url = url_for("content_action", obj, SUBMIT)
        self.as_author.post(url, data)
        revisions = history(obj).count()
        response = self.as_author.post(url, data, follow=True)
        self.assertContains(response, "Something changed")
        self.assertEqual(history(obj).count(), revisions)

    def test_incomplete_translation_cannot_be_submitted(self):
        obj = make_content("usecases", self.author)
        add_text(obj, "de", title="Ohne Zielgruppe", slug="ohne", persona="", intro="", body="")
        self.refused(Refusal.INCOMPLETE, obj, SUBMIT, self.author)
        response = press(self.as_author, obj, SUBMIT)
        self.assertContains(self.as_author.get(response.url), "needs at least a title")

    def test_only_one_published_starter_guide(self):
        first, second = make_content("guides", self.author), make_content("guides", self.author)
        type(first).objects.update(is_starter=True)
        act(first, (SUBMIT, self.author), (APPROVE, self.editor), (PUBLISH, self.author))
        act(second, (SUBMIT, self.author), (APPROVE, self.editor))
        self.refused(Refusal.STARTER_CONFLICT, second, PUBLISH, self.author)
        self.assertEqual(fresh(second).status, "approved")

    def test_withdraw_returns_to_draft(self):
        obj = make_submitted("prompts", self.author)
        press(self.as_author, obj, "withdraw")
        obj = fresh(obj)
        self.assertEqual((obj.status, obj.review_revision_id), ("draft", None))
        self.assertEqual(self.as_editor.get(url_for("review", obj)).status_code, 404)

    def test_unknown_action_is_not_found(self):
        obj = make_content("prompts", self.author)
        for action in ("request_rework", "delete", "nope"):
            self.assertEqual(self.as_author.post(url_for("content_action", obj, action)).status_code, 404)


class NotificationTests(WorkflowTestCase):
    def test_result_reaches_the_author_until_acknowledged(self):
        obj = make_submitted("guides", self.author)
        decide(self.as_editor, obj, "rework", "Add <b>sources</b>")
        page = self.as_author.get(reverse("studio:dashboard"))
        self.assertContains(page, "Add &lt;b&gt;sources&lt;/b&gt;")
        self.as_author.get(reverse("studio:dashboard"))
        self.assertEqual(Notification.objects.filter(read_at=None).count(), 1, "looking is not acknowledging")
        entry = Notification.objects.get()
        self.assertEqual((entry.recipient, entry.actor, entry.note), (self.author, self.editor, "Add <b>sources</b>"))
        self.as_author.post(reverse("studio:feedback_read"), {"id": [entry.pk]})
        self.assertFalse(Notification.objects.filter(read_at=None).exists())
        self.assertNotContains(self.as_author.get(reverse("studio:dashboard")), "New review results")

    def test_settled_results_disappear_from_badge_and_dashboard(self):
        def shown():
            page = self.as_author.get(reverse("studio:dashboard"))
            counts = re.findall(r'data-count="(\d+)"', page.content.decode())
            entries = [entry.event_type for entry in page.context["feedback"]]
            self.assertEqual(counts, [str(len(entries))] if entries else [], "badge and list agree")
            return entries

        for key in MODELS:
            with self.subTest(type=key):
                obj = act(make_submitted(key, self.author), (REWORK, self.editor, "a"))
                self.assertEqual(shown(), [Notification.REWORK_REQUESTED])
                act(obj, (SUBMIT, self.author))
                self.assertEqual(shown(), [])
                act(obj, (REWORK, self.editor, "b"))
                self.assertEqual(shown(), [Notification.REWORK_REQUESTED], "only the newest result counts")
                act(obj, (SUBMIT, self.author), (APPROVE, self.editor))
                self.assertEqual(shown(), [Notification.REVIEW_APPROVED])
                act(obj, (PUBLISH, self.author))
                self.assertEqual(shown(), [])

    def test_result_about_deleted_content_stays_until_acknowledged(self):
        obj = act(make_submitted("guides", self.author), (APPROVE, self.editor))
        type(obj)._default_manager.filter(pk=obj.pk).delete()
        page = self.as_author.get(reverse("studio:dashboard"))
        self.assertContains(page, "New review results")
        self.assertContains(page, 'data-count="1"')

    def test_nobody_reads_or_clears_foreign_notifications(self):
        decide(self.as_editor, make_submitted("guides", self.author), "rework", "Private words")
        other = signed_in(self.other_author)
        self.assertNotContains(other.get(reverse("studio:dashboard")), "Private words")
        other.post(reverse("studio:feedback_read"), {"id": [Notification.objects.get().pk]})
        self.assertIsNone(Notification.objects.get().read_at)

    def test_one_per_decision_and_none_for_oneself(self):
        for key in MODELS:
            Notification.objects.all().delete()
            obj = act(make_content(key, self.author), (SUBMIT, self.author), (REWORK, self.editor, "a"),
                      (SUBMIT, self.author), (APPROVE, self.editor), (PUBLISH, self.author))
            with self.subTest(type=key):
                self.assertEqual(
                    sorted(Notification.objects.values_list("event_type", flat=True)),
                    sorted([Notification.REWORK_REQUESTED, Notification.REVIEW_APPROVED]),
                )
                self.assertEqual({n.content_type for n in Notification.objects.all()},
                                 {ContentType.objects.get_for_model(obj)})
        Notification.objects.all().delete()
        act(make_submitted("guides", self.admin), (APPROVE, self.admin))
        self.assertFalse(Notification.objects.exists())

    def test_refused_decision_notifies_nobody(self):
        obj = make_submitted("guides", self.author)
        self.refused(Refusal.STALE, obj, APPROVE, self.editor, token="old")
        self.assertFalse(Notification.objects.exists())


class ConcurrentDecisionTests(TransactionTestCase):
    """Two people press different buttons at the same moment."""

    def test_exactly_one_decision_wins(self):
        translation.activate("en")
        author, first, second = make_user("a", "Author"), make_user("e1", "Editor"), make_user("e2", "Editor")
        for key in MODELS:
            obj = make_submitted(key, author)
            token = workflow_token(obj)
            barrier, results = threading.Barrier(2), []

            def run(actor, action, obj=obj, token=token, barrier=barrier, results=results):
                try:
                    barrier.wait(10)
                    perform(obj, action, actor=actor, token=token, note="reason")
                    results.append("done")
                except WorkflowRefused as refused:
                    results.append(refused.reason)
                finally:
                    connection.close()

            threads = [threading.Thread(target=run, args=args) for args in ((first, APPROVE), (second, REWORK))]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(30)
            with self.subTest(type=key):
                self.assertEqual(sorted(results), ["done", Refusal.STALE])
                self.assertEqual(Notification.objects.filter(object_id=obj.pk, content_type=ContentType.objects.get_for_model(obj)).count(), 1)


class OutdatedPageTests(WorkflowTestCase):
    """Two people, or two tabs: whoever acts on an outdated page is told so."""

    def test_every_action_refuses_the_token_of_an_older_state(self):
        steps = {
            SUBMIT: (), APPROVE: ((SUBMIT, self.author),), REWORK: ((SUBMIT, self.author),),
            PUBLISH: ((SUBMIT, self.author), (APPROVE, self.editor)), ARCHIVE: (),
            RESTORE: ((ARCHIVE, self.author),),
        }
        for key in MODELS:
            for action, before in steps.items():
                obj = make_content(key, self.author)
                outdated = workflow_token(fresh(obj))
                obj = act(obj, *before)
                if not before:
                    edit(self.as_author, obj, title="Changed in another tab")
                for token in (outdated, "", "x"):
                    with self.subTest(type=key, action=action, token=token[:3]):
                        self.refused(Refusal.STALE, obj, action, self.admin, token=token, note="n")
                self.assertEqual(fresh(obj).status, obj.status)

    def test_taking_back_does_not_undo_an_approval_nobody_saw(self):
        for key in MODELS:
            obj = make_submitted(key, self.author)
            data = form_data(self.as_author.get(url_for("content_edit", obj)), "workflow-form")
            act(obj, (APPROVE, self.editor))
            url = url_for("content_action", obj, "withdraw")
            with self.subTest(type=key):
                response = self.as_author.post(url, data, follow=True)
                self.assertContains(response, "Something changed since you opened this page")
                self.assertEqual(fresh(obj).status, "approved")
                press(self.as_author, obj, "withdraw")
                self.assertEqual(fresh(obj).status, "draft")

    def test_deleting_and_removing_a_language_need_the_current_state(self):
        as_admin = signed_in(self.admin)
        for key in MODELS:
            obj = make_content(key, self.author, languages=("en", "de"))
            delete = form_data(as_admin.get(url_for("content_delete", obj)), "delete-form")
            language = form_data(as_admin.get(url_for("content_edit", obj)), "translation-form")
            edit(self.as_author, obj, title="Newer")
            with self.subTest(type=key):
                as_admin.post(url_for("content_delete", obj), delete)
                as_admin.post(url_for("translation_delete", obj, "de"), language)
                self.assertEqual(set(fresh(obj).get_available_languages()), {"en", "de"})


class ReviewsFromBeforeTheStudioTests(WorkflowTestCase):
    """Review and approved rows without a record of the reviewed content."""

    def make_legacy(self, key, *steps):
        obj = act(make_content(key, self.author), (SUBMIT, self.author), *steps)
        MODELS[key].objects.filter(pk=obj.pk).update(
            review_payload_fingerprint="", review_revision=None, approved_revision=None)
        return fresh(obj)

    def test_unproven_approval_cannot_be_published_and_leads_back_to_review(self):
        for key in MODELS:
            obj = self.make_legacy(key, (APPROVE, self.editor))
            with self.subTest(type=key):
                self.refused(Refusal.REVIEW_UNPROVEN, obj, PUBLISH, self.author)
                page = self.as_author.get(url_for("content_edit", obj))
                self.assertContains(page, "Please submit it once more")
                self.assertNotContains(page, url_for("content_action", obj, PUBLISH))
                url = f"{url_for('content_edit', obj)}?content=en"
                self.as_author.post(url, {**form_data(self.as_author.get(url)), "then": "submit"})
                self.assertEqual(fresh(obj).status, "review")
                act(obj, (APPROVE, self.editor), (PUBLISH, self.author))
                self.assertEqual(fresh(obj).status, "published")

    def test_open_review_is_bound_to_what_the_reviewer_sees(self):
        for key in ("guides", "usecases", "comparisons"):
            obj = self.make_legacy(key)
            with self.subTest(type=key):
                decide(self.as_editor, obj, "approve")
                self.assertEqual(len(fresh(obj).review_payload_fingerprint), 64)
                obj.translations.update(title="Changed afterwards")
                self.refused(Refusal.CONTENT_CHANGED, obj, PUBLISH, self.author)

    def test_open_prompt_review_must_go_back_to_the_author(self):
        """Prompts are bound to a stored revision, which cannot be added later."""
        obj = self.make_legacy("prompts")
        self.assertContains(self.as_editor.get(url_for("review", obj)), "it cannot be approved")
        self.assertContains(decide(self.as_editor, obj, "approve"), "submitted for review again", status_code=422)
        self.assertEqual(fresh(obj).status, "review")
        decide(self.as_editor, obj, "rework", "Please submit again")
        act(obj, (SUBMIT, self.author), (APPROVE, self.editor), (PUBLISH, self.author))

    def test_what_is_online_stays_online(self):
        for key in MODELS:
            obj = make_published(key, self.author, self.editor)
            edit(self.as_author, obj, title="Next version")
            act(obj, (SUBMIT, self.author), (APPROVE, self.editor))
            MODELS[key].objects.filter(pk=obj.pk).update(review_payload_fingerprint="", review_revision=None, approved_revision=None)
            with self.subTest(type=key):
                self.assertContains(self.client.get(public_url(obj)), "First title en")

    def test_the_audit_lists_them_and_changes_nothing(self):
        legacy = [self.make_legacy(key, (APPROVE, self.editor)) for key in MODELS]
        act(make_submitted("guides", self.author), (APPROVE, self.editor))
        before = [workflow_token(obj) for obj in legacy]
        output = StringIO()
        call_command("audit_review_bindings", stdout=output)
        self.assertIn("4 to be submitted again", output.getvalue())
        self.assertEqual([workflow_token(fresh(obj)) for obj in legacy], before)
