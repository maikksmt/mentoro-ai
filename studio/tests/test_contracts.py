"""Promises that hold across the whole Studio rather than for one page."""
import re
from pathlib import Path

from django.conf import settings
from django.db import connection
from django.test import SimpleTestCase, TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import translation
from lxml import html
from reversion.models import Revision

from catalog.models import Tool
from compare.models import Comparison, ComparisonToolEntry
from compare.presentation import public_tool_entries
from core.editorial_revisions import history
from core.editorial_workflow import Refusal, WorkflowRefused, perform, workflow_token
from studio.tests.helpers import (
    APPROVE,
    MODELS,
    PUBLISH,
    act,
    decide,
    edit,
    fresh,
    make_content,
    make_people,
    make_published,
    make_submitted,
    make_tool,
    public_url,
    signed_in,
    text_of,
    url_for,
)


class StudioContractTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        make_people(cls)

    def setUp(self):
        translation.activate("en")
        self.as_author = signed_in(self.author)
        self.as_editor = signed_in(self.editor)
        self.as_admin = signed_in(self.admin)


class ReadingTests(StudioContractTests):
    def pages(self, obj):
        version = history(obj).first().pk
        shared = [reverse(f"studio:{name}") for name in ("dashboard", "content", "media")]
        own = [url_for("content_edit", obj), url_for("content_history", obj), url_for("content_version", obj, version)]
        previews = [url_for("content_preview", obj, language) for language in ("en", "de")]
        for url in (*shared, *own, *previews):
            yield self.as_author, url
        for url in (reverse("studio:reviews"), url_for("review", obj)):
            yield self.as_editor, url

    def test_looking_changes_nothing(self):
        """No page writes when it is opened - no version, no date, no status."""
        for key in MODELS:
            obj = make_submitted(key, self.author, languages=("en", "de"))
            before = (workflow_token(fresh(obj)), fresh(obj).updated_at, Revision.objects.count())
            for client, url in self.pages(obj):
                with self.subTest(url=url):
                    self.assertEqual(client.get(url).status_code, 200)
            self.assertEqual((workflow_token(fresh(obj)), fresh(obj).updated_at, Revision.objects.count()), before)

    def test_pages_show_no_template_remains_and_open_new_tabs_safely(self):
        obj = make_submitted("guides", self.author, languages=("en", "de"))
        for client, url in self.pages(obj):
            page = client.get(url).content.decode()
            with self.subTest(url=url):
                self.assertNotRegex(html.fromstring(page).text_content(), r"\{#|#\}|\{%|%\}|\{\{|\}\}")
                for link in html.fromstring(page).xpath("//a[@target='_blank']"):
                    self.assertIn("noopener", link.get("rel", ""), link.get("href"))

    def test_preview_exists_only_for_stored_languages(self):
        for key in MODELS:
            obj = make_content(key, self.author)
            with self.subTest(type=key):
                self.assertNotContains(self.as_author.get(url_for("content_edit", obj) + "?content=de"), "/preview/de/")
                self.assertEqual(self.as_author.get(url_for("content_preview", obj, "de")).status_code, 404)


class NeverPublishedTests(StudioContractTests):
    def test_a_draft_that_was_never_published_is_nowhere(self):
        lists = {"guides": "guides", "prompts": "prompts", "usecases": "usecases", "comparisons": "compare"}
        tool = make_tool()
        for key in MODELS:
            online = make_published(key, self.author, self.editor, title="Visible", tools=(tool,))
            draft = act(make_submitted(key, self.author, title="Hiddenword", tools=(tool,)), (APPROVE, self.editor))
            slug = text_of(draft).slug
            online_url = public_url(online)
            address = online_url.replace(text_of(online).slug, slug)
            pages = ["/en/", "/en/sitemap.xml", "/en/search/?q=Hiddenword", f"/en/{lists[key]}/", online_url]
            for url in (*pages, tool.get_absolute_url()):
                with self.subTest(type=key, url=url):
                    response = self.client.get(url)
                    self.assertEqual(response.status_code, 200)
                    page = response.content.decode().replace("q=Hiddenword", "")
                    self.assertNotIn("Hiddenword en", page)
                    self.assertNotIn(slug, page)
            self.assertEqual(self.client.get(address).status_code, 404)
            self.assertEqual(self.client.get(f"/en/preview/{key}/{draft.pk}/").status_code, 404)


class LongTitleTests(StudioContractTests):
    def test_a_pasted_line_break_does_not_end_up_in_the_title(self):
        obj = make_content("guides", self.author)
        edit(self.as_author, obj, title="A title \r\n over two lines")
        self.assertEqual(text_of(obj).title, "A title over two lines")


class NextStepTests(StudioContractTests):
    def test_the_bar_that_stays_in_view_offers_the_next_step(self):
        for obj, client, label in (
            (make_content("prompts", self.author), self.as_author, "Submit"),
            (act(make_submitted("prompts", self.author), (APPROVE, self.editor)), self.as_author, "Publish"),
            (make_submitted("prompts", self.author), self.as_admin, "Review"),
            (make_submitted("prompts", self.author), self.as_author, None),
        ):
            page = html.fromstring(client.get(url_for("content_edit", obj)).content.decode())
            shortcuts = page.xpath("//*[@data-press='main-action']")
            with self.subTest(label=label):
                self.assertEqual([link.text for link in shortcuts], [label] if label else [])
                self.assertEqual(len(page.xpath("//*[@id='main-action']")), len(shortcuts))


class FeedbackTests(StudioContractTests):
    def test_what_needs_work_comes_first(self):
        rework, approved = (make_submitted("guides", self.author, title=title) for title in ("Older", "Newer"))
        decide(self.as_editor, rework, "rework", "Please shorten.")
        decide(self.as_editor, approved, "approve")
        page = self.as_author.get(reverse("studio:dashboard")).content.decode()
        self.assertLess(page.index("Older en"), page.index("Newer en"))

    def test_the_reason_is_plain_text_in_the_words_of_the_reviewer(self):
        reason = "<script>alert(1)</script><b>first line</b>\nsecond line"
        for key in MODELS:
            obj = make_submitted(key, self.author)
            decide(self.as_editor, obj, "rework", reason)
            self.assertEqual(fresh(obj).review_note.replace("\r\n", "\n"), reason)
            for url in (reverse("studio:dashboard"), url_for("content_edit", obj)):
                for language in ("en", "de"):
                    with self.subTest(type=key, url=url, language=language):
                        page = self.as_author.get(url.replace("/en/", f"/{language}/")).content.decode()
                        self.assertNotIn("<b>first line", page)
                        self.assertIn("&lt;b&gt;first line&lt;/b&gt;", page)
                        self.assertIn("second line", page)
            translation.activate("en")


class DamagedBindingTests(StudioContractTests):
    def test_a_review_that_points_elsewhere_approves_nothing(self):
        """Only possible by hand in the database; still never an approval."""
        first, second = (make_submitted("prompts", self.author) for _ in range(2))
        prompts = MODELS["prompts"]._default_manager
        for damage in (
            {"review_revision_id": second.review_revision_id, "approved_revision_id": None},
            {"review_revision_id": first.review_revision_id, "approved_revision_id": first.review_revision_id},
        ):
            prompts.filter(pk=first.pk).update(**damage)
            revisions = Revision.objects.count()
            with self.subTest(damage=damage):
                with self.assertRaises(WorkflowRefused) as caught:
                    perform(first, APPROVE, actor=self.editor, token=workflow_token(fresh(first)))
                self.assertEqual(caught.exception.reason, Refusal.REVIEW_UNPROVEN)
                self.assertEqual((fresh(first).status, Revision.objects.count()), ("review", revisions))

    def test_approval_binds_the_version_that_was_submitted(self):
        for key in MODELS:
            submitted = make_submitted(key, self.author)
            approved = act(submitted, (APPROVE, self.editor))
            published = act(approved, (PUBLISH, self.author))
            with self.subTest(type=key):
                self.assertEqual(approved.review_payload_fingerprint, submitted.review_payload_fingerprint)
                self.assertNotEqual(approved.review_payload_fingerprint, "")
                self.assertEqual(published.reviewed_by, self.editor)
                if key == "prompts":
                    self.assertEqual(approved.approved_revision_id, submitted.review_revision_id)
                    self.assertEqual(published.approved_revision_id, submitted.review_revision_id)


class LockingTests(StudioContractTests):
    def test_saving_locks_the_content_before_it_writes(self):
        """So a decision and an edit can never both work on the same state."""
        for key, model in MODELS.items():
            obj = make_submitted(key, self.author)
            table = model._meta.db_table
            with CaptureQueriesContext(connection) as queries:
                edit(self.as_author, obj, title="Changed")
            statements = [query["sql"] for query in queries]
            lock = next(i for i, sql in enumerate(statements) if f'FROM "{table}"' in sql and "FOR UPDATE" in sql)
            writes = [i for i, sql in enumerate(statements) if re.match(rf'(INSERT INTO|UPDATE|DELETE FROM) "{table}', sql)]
            with self.subTest(type=key):
                self.assertTrue(writes)
                self.assertLess(lock, writes[0])


class DeletedToolTests(StudioContractTests):
    def test_the_guard_is_in_the_studio_and_scripts_still_cascade(self):
        """``tool.delete()`` in a script takes the entries along; the public
        comparison then simply leaves the tool out."""
        tools = make_tool("Gone"), make_tool("Stays")
        comparison = make_published("comparisons", self.author, self.editor, tools=tools)
        Tool.objects.get(pk=tools[0].pk).delete()
        self.assertEqual(ComparisonToolEntry.objects.filter(comparison=comparison).count(), 1)
        self.assertEqual(len(public_tool_entries(Comparison.objects.get(pk=comparison.pk), "en")), 1)
        page = self.client.get(public_url(comparison))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "Stays")


class TextEditorTests(SimpleTestCase):
    """The settings of the text editor decide what ends up in the content."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.script = (Path(settings.BASE_DIR) / "static/js/studio-editor.js").read_text()

    def test_text_looks_as_on_the_public_page(self):
        self.assertIn("body_class: 'prose reading-column richtext-body'", self.script)

    def test_only_the_main_heading_is_reserved(self):
        self.assertIn("invalid_elements: 'h1'", self.script)
        for limit in ("valid_elements:", "extended_valid_elements", "valid_classes", "valid_styles"):
            self.assertNotIn(limit, self.script.replace("invalid_elements:", ""))

    def test_every_tool_the_editor_had_is_still_there(self):
        plugins = " ".join(re.findall(r"plugins: (.*?),\n", self.script, re.DOTALL))
        for name in ["anchor", "autolink", "autoresize", "charmap", "code", "codesample", "emoticons", "fullscreen", "image", "link", "lists", "media", "preview", "quickbars", "searchreplace", "table", "visualblocks", "visualchars", "wordcount"]:
            self.assertRegex(plugins, rf"\b{name}\b")
        toolbar = re.search(r"FULL_TOOLBAR = (.*?);", self.script, re.DOTALL)[1]
        for name in ["fullscreen", "preview", "code", "undo", "redo", "styles", "bold", "italic", "underline", "removeformat", "alignleft", "aligncenter", "alignright", "alignjustify", "bullist", "numlist", "outdent", "indent", "table", "link", "image", "media", "charmap", "codesample", "visualblocks", "visualchars", "searchreplace", "emoticons", "wordcount"]:
            self.assertRegex(toolbar, rf"\b{name}\b")
        self.assertIn("menubar: false", self.script)
        self.assertNotIn("visualblocks_default_state: true", self.script)

    def test_uploads_go_to_the_studio_only(self):
        self.assertIn("images_upload_handler", self.script)
        self.assertNotIn("/admin/", self.script)


class GermanTests(SimpleTestCase):
    def test_no_text_of_the_studio_is_left_in_english(self):
        """Every message used by the Studio has a finished German translation."""
        catalogue = (Path(settings.BASE_DIR) / "locale/de/LC_MESSAGES/django.po").read_text()
        for entry in catalogue.split("\n\n"):
            if not re.search(r"^#: .*\b(studio/|core/(editorial|reference))", entry, re.MULTILINE):
                continue
            with self.subTest(entry=entry[:200]):
                self.assertNotRegex(entry, r"(?m)^#,.*fuzzy")
                texts = re.findall(r'^msgstr(?:\[\d\])? ((?:".*"\n?)+)', entry, re.MULTILINE)
                self.assertTrue(texts)
                self.assertTrue(all(text.replace('"', "").strip() for text in texts))
                self.assertNotRegex(" ".join(texts), r"(?i)\b(du|dir|dich|dein(e[nmrs]?)?|euch|euer)\b", "The Studio says Sie.")
