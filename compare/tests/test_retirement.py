"""Comparisons are retired: nothing public, nothing to edit, nothing lost."""
from __future__ import annotations

import json
import tempfile
from io import StringIO
from pathlib import Path
from unittest import mock

from django.contrib.auth.models import Group
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.core.management import CommandError, call_command
from django.test import TestCase
from django.urls import reverse
from reversion.models import Version

from accounts.signals import ensure_editorial_groups
from compare.models import Comparison, ComparisonToolEntry
from core.editorial_actions import EditorialAction
from core.editorial_content import creating, editing
from core.editorial_revisions import recover_deleted
from core.editorial_workflow import Refusal, WorkflowRefused, perform, workflow_token
from core.models import EditorialWorkflowNotification
from guides.models import GuideItem
from studio.tests.helpers import (
    APPROVE,
    PUBLISH,
    SUBMIT,
    act,
    add_text,
    form_data,
    fresh,
    make_content,
    make_people,
    make_published,
    make_stored_comparison,
    make_tool,
    public_url,
    signed_in,
    text_of,
)


def snapshot() -> list:
    """Everything stored about comparisons."""
    models = [Comparison, ComparisonToolEntry]
    models += [model._parler_meta.root_model for model in models]
    return [list(model._default_manager.order_by("pk").values()) for model in models] + [Version.objects.count()]


class RetirementTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        make_people(cls)
        cls.tool = make_tool("Compared tool")
        cls.comparison = make_stored_comparison(
            cls.author, title="Oldword", languages=("en", "de"), tools=(cls.tool,), published_by=cls.editor)

    def setUp(self):
        cache.clear()


class PublicTests(RetirementTestCase):
    def test_every_former_address_is_gone_for_everybody(self):
        addresses = [public_url(self.comparison, language) for language in ("en", "de")]
        self.assertIn("/compare/", addresses[0])
        for client in (self.client, signed_in(self.superuser)):
            for url in (*addresses, "/en/compare/", "/de/compare/", "/en/compare/?q=x", "/en/compare/never/"):
                with self.subTest(url=url):
                    response = client.get(url)
                    self.assertEqual(response.status_code, 410)
                    self.assertNotContains(response, "Oldword", status_code=410)

    def test_the_answer_reads_no_comparison_and_offers_a_way_on(self):
        with mock.patch.object(Comparison._default_manager, "get_queryset", side_effect=AssertionError):
            english, german = self.client.get("/en/compare/x/"), self.client.get("/de/compare/x/")
        self.assertContains(english, 'href="/en/catalog/"', status_code=410)
        self.assertContains(german, "Vergleiche gibt es nicht mehr", status_code=410)

    def test_no_public_page_mentions_or_links_one(self):
        make_published("prompts", self.author, self.editor, title="Oldword prompt")
        for language in ("en", "de"):
            for path in ("", "what-to-find/", "search/?q=Oldword", "search/?q=Compared", "catalog/", "guides/", "prompts/",
                         "prompt-studio/", "usecases/", "glossary/", "sitemap.xml", f"catalog/{self.tool.slug}/"):
                with self.subTest(language=language, path=path):
                    response = self.client.get(f"/{language}/{path}")
                    self.assertEqual(response.status_code, 200)
                    self.assertNotContains(response, "/compare/")
                    self.assertNotContains(response, f"Oldword {language}")
                    self.assertNotContains(response, "Vergleiche" if language == "de" else "Comparisons")

    def test_a_guide_leaves_out_its_link_to_one(self):
        guide = make_content("guides", self.author)
        section = guide.sections.first()
        with editing(guide, actor=self.author, comment="link"):
            item = GuideItem.objects.create(section=section, kind="comparison", content_object=self.comparison, order=9)
            add_text(item, "en", title="Oldlink", teaser="")
        guide = act(guide, (SUBMIT, self.author), (APPROVE, self.editor), (PUBLISH, self.author))
        page = self.client.get(public_url(guide))
        self.assertContains(page, "Link 1 en")
        self.assertNotContains(page, "Oldlink")

        # Saving the guide keeps the stored link; nobody decided to remove it.
        author = signed_in(self.author)
        url = reverse("studio:content_edit", args=("guides", guide.pk))
        edit_page = author.get(url)
        self.assertContains(edit_page, "no longer offered")
        response = author.post(url, {**form_data(edit_page), "text-title": "New title"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(text_of(fresh(guide)).title, "New title")
        self.assertEqual(GuideItem.objects.get(pk=item.pk).content_object, self.comparison)


class WritingTests(RetirementTestCase):
    def test_the_studio_has_no_place_for_them(self):
        for person in (self.author, self.editor, self.superuser):
            client = signed_in(person)
            names = ["dashboard", "content", "content_choose", "deleted", "help"]
            for name in names if person == self.author else [*names, "reviews"]:
                with self.subTest(person=person.username, page=name):
                    page = client.get(reverse(f"studio:{name}"))
                    self.assertEqual(page.status_code, 200)
                    self.assertNotContains(page, "omparison")
                    self.assertNotContains(page, "Oldword")

    def test_direct_requests_change_nothing(self):
        before = snapshot()
        pk, version = self.comparison.pk, Version.objects.get_for_object(self.comparison).first().pk
        for person in (self.author, self.editor, self.superuser):
            client = signed_in(person)
            for name, args in (
                ("content_type", ()), ("content_new", ()), ("content_edit", (pk,)), ("content_preview", (pk, "en")),
                ("public_page", (pk, "en")), ("content_changes", (pk,)), ("content_history", (pk,)),
                ("content_version", (pk, version)), ("content_delete", (pk,)), ("content_action", (pk, "publish")),
                ("content_action", (pk, "archive")), ("review", (pk,)),
            ):
                url = reverse(f"studio:{name}", args=("comparisons", *args))
                for method in ("get", "post"):
                    with self.subTest(person=person.username, url=url, method=method):
                        self.assertIn(getattr(client, method)(url, {"text-title": "X"}).status_code, (403, 404, 405))
        self.assertEqual(client.post("/en/compare/", {"title": "X"}).status_code, 410)
        self.assertEqual(snapshot(), before)

    def test_the_services_refuse_everybody(self):
        before = snapshot()
        for person in (self.author, self.superuser):
            with self.subTest(person=person.username):
                with self.assertRaises(PermissionDenied), creating(Comparison, actor=person):
                    self.fail("must not start")
                with self.assertRaises(PermissionDenied), editing(self.comparison, actor=person, comment="x"):
                    self.fail("must not start")
                for action in EditorialAction:
                    with self.assertRaises(WorkflowRefused) as refused:
                        perform(self.comparison, action, actor=person, token=workflow_token(self.comparison), note="x")
                    self.assertEqual(refused.exception.reason, Refusal.RETIRED)
        self.assertEqual(snapshot(), before)

    def test_a_deleted_one_cannot_be_recovered_by_accident(self):
        version = Version.objects.get_for_object(self.comparison).first()
        with self.assertRaises(PermissionDenied):
            recover_deleted(version, actor=self.superuser)

    def test_authors_and_editors_lose_the_permissions(self):
        ensure_editorial_groups(sender=None)
        for name in ("Author", "Editor"):
            apps = set(Group.objects.get(name=name).permissions.values_list("content_type__app_label", flat=True))
            self.assertNotIn("compare", apps)
            self.assertIn("guides", apps)

    def test_an_old_review_result_neither_breaks_nor_counts(self):
        EditorialWorkflowNotification.objects.all().update(read_at=None)
        self.assertTrue(EditorialWorkflowNotification.objects.filter(recipient=self.author).exists())
        page = signed_in(self.author).get(reverse("studio:dashboard"))
        self.assertEqual(page.status_code, 200)
        self.assertNotContains(page, "Oldword")
        self.assertNotContains(page, "new review results</span>")


class PreservationTests(RetirementTestCase):
    def test_the_archive_counts_and_exports_everything_and_changes_nothing(self):
        guide = make_content("guides", self.author)
        text = text_of(guide)
        type(text).objects.filter(pk=text.pk).update(
            body='<p><a href="/en/compare/old/">Old</a> <img src="/media/x.png" alt=""></p>')
        self.comparison.translations.filter(language_code="en").update(body='<img src="/media/own.png" alt="A">')
        before, output = snapshot(), StringIO()
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "comparisons.json"
            call_command("comparison_archive", "--output", str(target), stdout=output)
            data = json.loads(target.read_text("utf-8"))
        self.assertEqual(snapshot(), before)
        self.assertEqual(data["counts"]["comparisons"], 1)
        self.assertEqual(data["counts"]["translations"], 2)
        self.assertEqual(data["counts"]["entries"], 1)
        self.assertEqual(data["counts"]["entry translations"], 2)
        self.assertEqual(data["counts"]["published snapshots"], 1)
        (comparison,) = data["comparisons"]
        self.assertEqual({row["title"] for row in comparison["translations"]}, {"Oldword en", "Oldword de"})
        self.assertEqual(comparison["entries"][0]["tool_slug"], self.tool.slug)
        self.assertEqual(comparison["live_i18n"]["en"]["title"], "Oldword en")
        self.assertTrue(comparison["live_entries"])
        self.assertEqual(comparison["images"], ["/media/own.png"])
        self.assertTrue(data["versions"])
        self.assertEqual(data["links"], [f"guide {guide.pk}: text (en)"])
        self.assertIn("1  comparisons", output.getvalue())

    def test_an_export_can_be_checked_against_the_database(self):
        self.comparison.translations.filter(language_code="en").update(
            body='<img src="/media/there.png"> <img src="/media/gone.png"> <img src="https://example.com/x.png">')
        with tempfile.TemporaryDirectory() as folder, self.settings(MEDIA_ROOT=folder):
            image, target = Path(folder) / "there.png", Path(folder) / "before.json"
            image.write_bytes(b"image")
            call_command("comparison_archive", output=target, stdout=StringIO())
            data = json.loads(target.read_text("utf-8"))
            self.assertEqual(set(data["files"]), {"/media/there.png", "/media/gone.png"})
            self.assertIsNone(data["files"]["/media/gone.png"])
            for address in data["addresses"]:
                with self.subTest(address=address):
                    self.assertEqual(self.client.get(address).status_code, 410)
            self.assertGreater(len(data["addresses"]), 2)
            self.assertEqual((data["rights"]["group Author"], data["rights"]["group Editor"]), ([], []))
            output = StringIO()
            call_command("comparison_archive", compare=target, stdout=output)
            self.assertIn("Unchanged", output.getvalue())
            image.write_bytes(b"other")
            with self.assertRaisesMessage(CommandError, "files: /media/there.png has changed"):
                call_command("comparison_archive", compare=target, stdout=StringIO())
            image.write_bytes(b"image")
            self.comparison.translations.filter(language_code="de").update(title="Changed")
            with self.assertRaisesMessage(CommandError, f"comparisons: {self.comparison.pk} has changed"):
                call_command("comparison_archive", compare=target, stdout=StringIO())

    def test_the_published_state_stays_readable_in_the_database(self):
        stored = Comparison.objects.get(pk=self.comparison.pk)
        self.assertEqual(stored.status, "published")
        self.assertEqual(stored.live_i18n["de"]["title"], "Oldword de")
        self.assertEqual(stored.live_entries[0]["tool_id"], self.tool.pk)
