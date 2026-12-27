"""
Publishing is one unit: status, public snapshot, revision and the marker that
points from the content to that revision. Either all of it exists afterwards
or none of it - and a failed attempt leaves nothing behind for the next one.
"""
from unittest import mock

import reversion
from django.test import SimpleTestCase, TestCase
from reversion.models import Revision, Version
from reversion.signals import post_revision_commit

from core import editorial_actions
from core.editorial_actions import (
    PUBLISH_MARKER_RECEIVER_UID,
    EditorialAction,
    EditorialActionError,
    EditorialActionErrorCode,
    apply_editorial_action,
    publish_marker_scope,
)
from studio.tests.helpers import (
    APPROVE,
    MODELS,
    PUBLISH,
    act,
    fresh,
    make_people,
    make_submitted,
)


def pending():
    """The markers waiting to be written. Purely in memory, hence the look inside."""
    return editorial_actions._pending_publish_markers.get()


class PublishIsOneUnitTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        make_people(cls)

    def approved(self, key):
        return act(make_submitted(key, self.author), (APPROVE, self.editor))

    def assert_untouched(self, obj, revisions):
        obj = fresh(obj)
        self.assertEqual(obj.status, "approved")
        self.assertFalse(obj.is_published)
        self.assertIsNone(obj.last_published_revision_id)
        self.assertFalse(obj.live_i18n)
        self.assertEqual(Revision.objects.count(), revisions)
        self.assertFalse(pending())

    def publish_and_check_marker(self, obj):
        known = set(Revision.objects.values_list("pk", flat=True))
        published = act(obj, (PUBLISH, self.author))
        (revision,) = Revision.objects.exclude(pk__in=known)
        marker = Version.objects.get(pk=published.last_published_revision_id)
        self.assertEqual((marker.revision_id, marker.object_id), (revision.pk, str(obj.pk)))
        self.assertFalse(pending())

    def test_a_failure_anywhere_leaves_nothing_behind(self):
        for key in MODELS:
            obj, other = self.approved(key), self.approved(key)
            # Prompts have their own publish step with its own names.
            module = "prompts.review_publish" if key == "prompts" else "core.editorial_actions"
            steps = ("_resolve_root_version", "_store_publish_marker") if key == "prompts" else ("_persist", "_resolve_root_version")
            for step in steps:
                with self.subTest(type=key, failing=step):
                    revisions = Revision.objects.count()
                    with (
                        mock.patch(f"{module}.{step}", side_effect=RuntimeError("injected")),
                        self.assertRaisesMessage(RuntimeError, "injected"),
                    ):
                        act(obj, (PUBLISH, self.author))
                    self.assert_untouched(obj, revisions)
            with self.subTest(type=key, after="failure"):
                self.publish_and_check_marker(other)
                self.assertIsNone(fresh(obj).last_published_revision_id)
                self.publish_and_check_marker(obj)

    def test_publishing_inside_a_foreign_revision_needs_a_scope(self):
        guide = self.approved("guides")
        revisions = Revision.objects.count()
        with self.assertRaises(EditorialActionError) as caught, reversion.create_revision():
            apply_editorial_action(guide, EditorialAction.PUBLISH, actor=self.author)
        self.assertEqual(caught.exception.code, EditorialActionErrorCode.MARKER_SCOPE_MISSING)
        self.assert_untouched(guide, revisions)


class MarkerScopeTests(SimpleTestCase):
    def test_scopes_nest_and_restore_what_was_there(self):
        self.assertIsNone(pending())
        with publish_marker_scope():
            outer = pending()
            self.assertEqual(outer, [])
            with publish_marker_scope():
                self.assertIsNot(pending(), outer)
            self.assertIs(pending(), outer)
        self.assertIsNone(pending())

    def test_a_failing_scope_is_cleared(self):
        with self.assertRaises(RuntimeError), publish_marker_scope():
            pending().append("leftover")
            raise RuntimeError
        self.assertIsNone(pending())

    def test_the_receiver_is_connected_once_and_kept_alive(self):
        def connected():
            return [entry[0][0] for entry in post_revision_commit.receivers].count(PUBLISH_MARKER_RECEIVER_UID)

        self.assertEqual(connected(), 1)
        post_revision_commit.connect(
            editorial_actions._write_pending_publish_markers, dispatch_uid=PUBLISH_MARKER_RECEIVER_UID, weak=False
        )
        self.assertEqual(connected(), 1)
