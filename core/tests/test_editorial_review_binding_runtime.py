"""
Beta 11.11B2A: the schema is in place and nothing uses it yet.

That "nothing" is the point of this module. B2A adds three columns for a
review-binding mechanism whose logic - the submit-time revision, the payload
fingerprint, the approval binding, the publish guard, the invalidation - all
arrives in later slices. Until then every existing workflow path has to behave
exactly as it did before, and the columns have to stay empty. A column that
starts collecting half-meaningful values before the rule that interprets them
exists is worse than no column at all.

The module also covers the visibility consequence of the migration's status
cleanup, because that is where B2A could actually take content offline:
downgraded rows must keep serving their published snapshot, and rows that were
never provably published must stay invisible.
"""
from typing import Any, ClassVar

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse

from catalog.models import Tool
from compare.models import Comparison
from core.models.editorial import EditorialWorkflowMixin as Workflow
from guides.models import Guide
from prompts.models import Prompt
from usecases.models import UseCase

User = get_user_model()

BINDING_FIELDS = ("review_revision_id", "approved_revision_id")


def refetch(obj):
    """django-fsm's protected ``status`` descriptor rejects the ``setattr``
    that ``refresh_from_db()`` performs, so reload through the manager."""
    return type(obj).objects.get(pk=obj.pk)


class ReviewBindingRuntimeTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser(
            "b2a-admin", "b2a-admin@example.com", "pw"
        )
        cls.author = User.objects.create_user(
            "b2a-author", "b2a-author@example.com", "pw", is_staff=True
        )
        Group.objects.get_or_create(name="Author")[0].user_set.add(cls.author)
        cls.tool = Tool.objects.create(slug="b2a-tool")
        cls.tool.create_translation("en", name="B2A Tool")

    def setUp(self):
        self.client.force_login(self.admin)

    def run_action(self, app_label, model_name, action, pk):
        return self.client.post(
            reverse(f"admin:{app_label}_{model_name}_changelist"),
            data={"action": action, "_selected_action": [str(pk)], "index": "0"},
            follow=True,
        )

    def assert_unbound(self, obj):
        reloaded = refetch(obj)
        for name in BINDING_FIELDS:
            self.assertIsNone(
                getattr(reloaded, name),
                f"{type(obj).__name__}.{name} was written - B2A must not activate "
                "the binding",
            )
        self.assertEqual(reloaded.review_payload_fingerprint, "")
        return reloaded


# ======================================================================
# Runtime non-activation
# ======================================================================


# ======================================================================
# Visibility after the migration's status cleanup
# ======================================================================


class DowngradedVisibilityTests(ReviewBindingRuntimeTestCase):
    """
    The two outcomes of the cleanup, checked against the real public surfaces
    rather than against the queryset alone.

    Rows are built in their *post-migration* shape (the migration itself is
    covered by the executor tests); what matters here is that the resulting
    states behave correctly.
    """

    SNAPSHOT_EN: ClassVar[dict[str, Any]] = {
        "en": {
            "title": "Published title",
            "slug": "b2a-live-slug",
            "public_slug": "b2a-live-slug",
            "intro": "published intro",
            "body": "published body",
        }
    }

    def _make(self, model, *, status, snapshot, marker, slug, extra=None,
              is_published=None):
        """
        Beta 11.11D1: ``is_published`` now models "was this ever really
        published", and defaults to whether the fixture asked for a live
        snapshot.

        Before D1 the public querysets proved a past publication with
        ``last_published_revision_id`` alone, so these fixtures only ever set
        that marker. D1 replaced the proof with ``is_published`` plus a real
        snapshot, because the marker is a legacy ``reversion.Version`` id that
        only ``core.admin``'s publish action writes - the editorial-view
        publish path leaves it NULL (Beta 11.11C4J-R3 audit). Every one of the
        four types sets ``is_published = True`` in its own
        ``on_after_publish()``, so a genuinely published row always carries
        it, and a row that only carries the marker is a state production does
        not produce. Deriving the default from ``snapshot`` keeps each
        existing call site meaning exactly what it always meant - "previously
        published" where it passes a snapshot, "never published" where it
        passes ``{}`` - without having to restate it at every call.
        """
        obj = model.objects.create(author=self.author)
        obj.create_translation(
            "en",
            title="Current draft title",
            intro="draft intro",
            body="draft body",
            slug=slug,
            **(extra or {}),
        )
        model.objects.filter(pk=obj.pk).update(
            status=status,
            live_i18n=snapshot,
            last_published_revision_id=marker,
            is_published=bool(snapshot) if is_published is None else is_published,
        )
        return refetch(obj)

    # -- never published -> draft -> invisible ---------------------------

    def test_never_published_downgrade_is_invisible_everywhere(self):
        cases = (
            (Guide, "guides", {}),
            (Prompt, "prompts", {"outro": "o"}),
            (UseCase, "usecases", {"outro": "o", "persona": "p"}),
            (Comparison, "compare", {}),
        )
        for model, app_label, extra in cases:
            with self.subTest(model=model._meta.label):
                obj = self._make(
                    model,
                    status=Workflow.STATUS_DRAFT,
                    snapshot={},
                    marker=None,
                    slug=f"b2a-never-{app_label}",
                    extra=extra,
                )
                self.assertFalse(
                    model.objects.visible_on_site().filter(pk=obj.pk).exists()
                )
                self.assertFalse(
                    model.objects.visible_in_language("en").filter(pk=obj.pk).exists()
                )
                response = self.client.get(
                    reverse(f"{app_label}:detail", args=[f"b2a-never-{app_label}"])
                )
                self.assertEqual(response.status_code, 404)

    def test_a_draft_with_only_a_legacy_marker_stays_invisible(self):
        """
        The fail-closed case: the marker alone used to keep such a row in
        ``visible_on_site()`` while ``review``, and its public page rendered
        the *current draft* because ``live_i18n`` was empty. After the cleanup
        it is ``draft`` and gone from every surface.
        """
        for model, app_label in (
            (Guide, "guides"),
            (Prompt, "prompts"),
            (UseCase, "usecases"),
            (Comparison, "compare"),
        ):
            with self.subTest(model=model._meta.label):
                obj = self._make(
                    model,
                    status=Workflow.STATUS_DRAFT,
                    snapshot={},
                    marker=555,
                    slug=f"b2a-marker-{app_label}",
                    extra={"outro": "o", "persona": "p"} if model is UseCase
                    else ({"outro": "o"} if model is Prompt else {}),
                )
                self.assertFalse(
                    model.objects.visible_on_site().filter(pk=obj.pk).exists()
                )

    # -- previously live -> rework -> still visible -----------------------

    def test_previously_published_downgrade_stays_visible_on_all_four_types(self):
        """
        The reason B2A widened ``EditorialQuerySet.LIVE_EDITING_STATUSES``.
        Without ``rework`` in that tuple, guides and prompts would have gone
        offline here while use cases and comparisons stayed up.
        """
        for model, app_label, extra, updates in (
            (Guide, "guides", {}, {}),
            (Prompt, "prompts", {"outro": "o"}, {}),
            (UseCase, "usecases", {"outro": "o", "persona": "p"}, {}),
            (Comparison, "compare", {}, {"live_entries": []}),
        ):
            with self.subTest(model=model._meta.label):
                obj = self._make(
                    model,
                    status=Workflow.STATUS_REWORK,
                    snapshot=self.SNAPSHOT_EN,
                    marker=777,
                    slug=f"b2a-live-{app_label}",
                    extra=extra,
                )
                if updates:
                    model.objects.filter(pk=obj.pk).update(**updates)

                self.assertTrue(
                    model.objects.visible_on_site().filter(pk=obj.pk).exists(),
                    f"{model._meta.label} in rework with a live snapshot went offline",
                )
                self.assertTrue(
                    model.objects.visible_in_language("en").filter(pk=obj.pk).exists()
                )

    def test_the_public_page_serves_the_snapshot_not_the_current_draft(self):
        for model, app_label, extra, updates in (
            (Guide, "guides", {}, {}),
            (Prompt, "prompts", {"outro": "o"}, {}),
            (UseCase, "usecases", {"outro": "o", "persona": "p"}, {}),
            (Comparison, "compare", {}, {"live_entries": []}),
        ):
            with self.subTest(model=model._meta.label):
                self._make(
                    model,
                    status=Workflow.STATUS_REWORK,
                    snapshot=self.SNAPSHOT_EN,
                    marker=777,
                    slug=f"b2a-served-{app_label}",
                    extra=extra,
                )
                obj = model.objects.get(
                    translations__slug=f"b2a-served-{app_label}"
                )
                if updates:
                    model.objects.filter(pk=obj.pk).update(**updates)

                response = self.client.get(
                    reverse(f"{app_label}:detail", args=["b2a-live-slug"])
                )
                self.assertEqual(response.status_code, 200)
                content = response.content.decode()
                self.assertIn("Published title", content)
                self.assertNotIn("Current draft title", content)

    def test_comparison_with_null_entries_is_not_kept_online_by_the_widening(self):
        """
        Comparison keeps its stricter override: ``live_entries IS NULL`` means
        the public page would have to read entries from the live rows, so such
        a record stays offline outside ``published`` - the ``rework`` widening
        does not change that.
        """
        obj = self._make(
            Comparison,
            status=Workflow.STATUS_REWORK,
            snapshot=self.SNAPSHOT_EN,
            marker=777,
            slug="b2a-null-entries",
        )
        Comparison.objects.filter(pk=obj.pk).update(live_entries=None)
        self.assertFalse(
            Comparison.objects.visible_on_site().filter(pk=obj.pk).exists()
        )

    def test_published_content_is_unaffected(self):
        for model, app_label, extra, updates in (
            (Guide, "guides", {}, {}),
            (Prompt, "prompts", {"outro": "o"}, {}),
            (UseCase, "usecases", {"outro": "o", "persona": "p"}, {}),
            (Comparison, "compare", {}, {"live_entries": []}),
        ):
            with self.subTest(model=model._meta.label):
                obj = self._make(
                    model,
                    status=Workflow.STATUS_PUBLISHED,
                    snapshot=self.SNAPSHOT_EN,
                    marker=888,
                    slug=f"b2a-pub-{app_label}",
                    extra=extra,
                )
                if updates:
                    model.objects.filter(pk=obj.pk).update(**updates)
                self.assertTrue(
                    model.objects.visible_on_site().filter(pk=obj.pk).exists()
                )
                self.assertEqual(refetch(obj).status, Workflow.STATUS_PUBLISHED)


# ======================================================================
# Admin and request smoke
# ======================================================================
