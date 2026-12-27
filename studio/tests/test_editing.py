"""Writing: create, reopen, translate, nested rows, validation, tampering."""
from unittest import mock

from django.contrib.contenttypes.models import ContentType
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone, translation
from lxml import html

from catalog.models import Category
from core.editorial_content import ContentConflict, content_token, editing
from core.editorial_revisions import history
from guides.models import Guide
from studio.tests.helpers import (
    APPROVE,
    MODELS,
    act,
    add_text,
    edit,
    form_data,
    fresh,
    make_content,
    make_people,
    make_published,
    make_submitted,
    make_tool,
    signed_in,
    text_of,
    url_for,
)


class EditingTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        make_people(cls)

    def setUp(self):
        translation.activate("en")
        self.client.force_login(self.author)

    def open(self, obj, language="en"):
        url = f"{url_for('content_edit', obj)}?content={language}"
        return url, form_data(self.client.get(url))


class CreateTests(EditingTestCase):
    def new(self, key, **changes):
        url = f"{reverse('studio:content_new', args=[key])}?content=en"
        data = form_data(self.client.get(url))
        data.update({"text-title": "A new text", "text-intro": "<p>Hello</p>", **changes})
        if key == "usecases":
            data.setdefault("text-persona", "Teams")
            data["text-persona"] = changes.get("text-persona", "Teams")
        return self.client.post(url, data)

    def test_new_content_is_a_draft_of_the_person_writing(self):
        for key, model in MODELS.items():
            with self.subTest(type=key):
                response = self.new(key, author=str(self.other_author.pk), status="published", is_published="on",
                                    published_at="2020-01-01", **{"settings-author": str(self.other_author.pk),
                                                                 "settings-status": "published"})
                obj = model.objects.get()
                self.assertRedirects(response, f"{url_for('content_edit', obj)}?content=en")
                self.assertEqual((obj.author, obj.status, obj.is_published, obj.published_at),
                                 (self.author, "draft", False, None))
                self.assertEqual(text_of(obj).title, "A new text")
                self.assertEqual(text_of(obj).slug, "a-new-text")
                self.assertEqual(obj.get_available_languages().count(), 1)
                self.assertEqual(history(obj).count(), 1)

    def test_missing_title_keeps_the_input_and_saves_nothing(self):
        response = self.new("prompts", **{"text-title": " ", "text-body": "<p>Long work</p>"})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(form_data(response)["text-body"], ["<p>Long work</p>"])
        self.assertContains(response, 'aria-invalid="true"', status_code=422)
        self.assertFalse(MODELS["prompts"].objects.exists())

    def test_two_texts_with_the_same_title_get_different_addresses(self):
        self.new("prompts")
        self.new("prompts")
        slugs = {text_of(obj).slug for obj in MODELS["prompts"].objects.all()}
        self.assertEqual(len(slugs), 2)

    def test_unknown_type_is_not_found(self):
        self.assertEqual(self.client.get("/en/studio/content/tools/new/").status_code, 404)


class SaveTests(EditingTestCase):
    def test_saved_text_comes_back_unchanged(self):
        for key in MODELS:
            obj = make_content(key, self.author)
            with self.subTest(type=key):
                edit(self.client, obj, title="Second title", body="<h2>Part</h2><p>Text &amp; more</p>")
                _, data = self.open(obj)
                self.assertEqual(data["text-title"], ["Second title"])
                self.assertEqual(data["text-body"], ["<h2>Part</h2><p>Text &amp; more</p>"])
                self.assertEqual(history(obj).count(), 2)

    def test_saving_without_a_change_creates_no_version(self):
        for key in MODELS:
            obj = make_content(key, self.author, languages=("en", "de"))
            edit(self.client, obj)
            before = history(obj).count()
            with self.subTest(type=key):
                edit(self.client, obj)
                self.assertEqual(history(obj).count(), before)

    def test_editing_one_language_leaves_the_other_alone(self):
        for key in MODELS:
            obj = make_content(key, self.author, languages=("en", "de"))
            with self.subTest(type=key):
                edit(self.client, obj, "de", title="Neuer Titel")
                self.assertEqual(text_of(obj, "de").title, "Neuer Titel")
                self.assertEqual(text_of(obj, "en").title, "First title en")

    def test_missing_language_is_an_empty_form_not_a_fallback(self):
        for key in MODELS:
            obj = make_content(key, self.author)
            _, data = self.open(obj, "de")
            with self.subTest(type=key):
                self.assertEqual(data["text-title"], [""])
                edit(self.client, obj, "de", title="Deutscher Titel", persona="Wer")
                self.assertEqual(text_of(obj, "de").title, "Deutscher Titel")
                self.assertEqual(text_of(obj, "en").title, "First title en")

    def test_protected_values_in_the_request_are_ignored(self):
        for key in MODELS:
            obj = make_content(key, self.author)
            url, data = self.open(obj)
            for prefix in ("", "settings-", "text-"):
                data |= {
                    f"{prefix}author": str(self.other_author.pk), f"{prefix}status": "published",
                    f"{prefix}published_at": "2020-01-01", f"{prefix}live_i18n": "{}", f"{prefix}is_published": "1",
                    f"{prefix}review_note": "x", f"{prefix}review_revision": "1",
                    f"{prefix}approved_revision": "1", f"{prefix}review_payload_fingerprint": "x",
                    f"{prefix}live_structure": "{{}}", f"{prefix}live_author": "x", f"{prefix}public_slug": "x", f"{prefix}language_code": "fr",
                    f"{prefix}master": "999",
                }
            with self.subTest(type=key):
                self.client.post(url, {**data, "text-title": "Changed"})
                obj = fresh(obj)
                self.assertEqual((obj.author, obj.status, obj.published_at, obj.review_note), (self.author, "draft", None, ""))
                self.assertEqual(
                    (obj.review_revision_id, obj.approved_revision_id, obj.review_payload_fingerprint, obj.live_structure),
                    (None, None, "", None),
                )
                self.assertEqual(list(obj.get_available_languages()), ["en"])

    def test_no_page_runs_a_script_from_the_text(self):
        """Text is stored as written and cleaned whenever it is shown."""
        evil = '<p onclick="x()">Marker</p><script>alert(1)</script><a href="javascript:x()">l</a><img src=x alt="x" onerror="alert(1)">'
        for key in MODELS:
            obj = make_content(key, self.author, title="<script>alert(2)</script>")
            edit(self.client, obj, body=evil)
            obj = act(obj, ("submit_for_review", self.author))
            pages = (
                (self.client, url_for("content_preview", obj, "en")),
                (self.client, url_for("content_version", obj, history(obj).first().pk)),
                (self.client, url_for("content_edit", obj)),
                (self.client, reverse("studio:content")),
                (signed_in(self.editor), url_for("review", obj)),
                (signed_in(self.editor), reverse("studio:reviews")),
            )
            for client, url in pages:
                with self.subTest(url=url):
                    page = html.fromstring(client.get(url).content.decode())
                    self.assertFalse(page.xpath("//*[@onclick='x()' or @onerror]"))
                    self.assertFalse(page.xpath("//a[starts-with(@href, 'javascript:')]"))
                    self.assertFalse([node for node in page.xpath("//script") if "alert(" in (node.text or "")])

    def test_incomplete_form_is_refused(self):
        """Too many fields for the server or a cut connection must not look
        like "the author removed the rest"."""
        obj = make_content("guides", self.author)
        url, data = self.open(obj)
        del data["form-complete"]
        self.assertEqual(self.client.post(url, data).status_code, 400)
        self.assertEqual(fresh(obj).sections.count(), 2)

    def test_address_in_use_is_reported_at_the_field(self):
        taken = text_of(make_content("prompts", self.other_author)).slug
        obj = make_content("prompts", self.author)
        response = edit(self.client, obj, slug=taken)
        self.assertEqual(response.status_code, 422)
        self.assertContains(response, "already in use", status_code=422)

    def test_one_failing_row_rolls_everything_back(self):
        obj = make_content("guides", self.author)
        with mock.patch("studio.forms.content.ContentEditor.save", side_effect=RuntimeError), self.assertRaises(RuntimeError):
            edit(self.client, obj, title="Never")
        self.assertEqual(text_of(obj).title, "First title en")
        self.assertEqual(history(obj).count(), 1)


class ConflictTests(EditingTestCase):
    def test_older_page_does_not_overwrite_a_newer_version(self):
        obj = make_content("comparisons", self.author)
        url, first = self.open(obj)
        _, second = self.open(obj)
        self.client.post(url, {**first, "text-title": "From tab one"})
        response = self.client.post(url, {**second, "text-title": "From tab two"})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(text_of(obj).title, "From tab one")
        data = form_data(response)
        self.assertEqual(data["text-title"], ["From tab two"])

        # The person decides to keep their own version.
        page = response.content.decode()
        self.assertIn('name="overwrite"', page)
        self.client.post(url, {**data, "overwrite": content_token(fresh(obj))})
        self.assertEqual(text_of(obj).title, "From tab two")

    def test_missing_token_counts_as_outdated(self):
        obj = make_content("prompts", self.author)
        url, data = self.open(obj)
        del data["token"]
        self.assertEqual(self.client.post(url, {**data, "text-title": "X"}).status_code, 409)

    def test_a_change_to_a_nested_row_counts(self):
        obj = make_content("guides", self.author)
        token = content_token(obj)
        obj.sections.first().translations.update(title="Changed elsewhere")
        with self.assertRaises(ContentConflict), editing(
            obj, actor=self.author, expected_token=token, comment="x"
        ):
            self.fail("must not start")


class GuideRowTests(EditingTestCase):
    def test_add_move_and_remove_sections_and_links(self):
        obj = make_content("guides", self.author, languages=("en", "de"))
        first, second = obj.sections.order_by("order")
        url, data = self.open(obj)
        data["section"] = [str(second.pk), "new-a1"]
        data |= {
            "section-new-a1-title": "Brand new", "section-new-a1-body": "<p>New</p>",
            "section-new-a1-item": ["new-b2"], "section-new-a1-item-new-b2-url": "https://example.org/",
            "section-new-a1-item-new-b2-title": "Elsewhere", "section-new-a1-item-new-b2-is_published": "on",
        }
        self.assertEqual(self.client.post(url, data).status_code, 302)
        sections = list(fresh(obj).sections.order_by("order"))
        self.assertEqual([text_of(section).title for section in sections], ["Section 2 en", "Brand new"])
        self.assertEqual(sections[1].items.get().url, "https://example.org/")
        self.assertEqual(text_of(sections[0], "de").title, "Section 2 de")
        self.assertFalse(Guide.sections.rel.related_model.objects.filter(pk=first.pk).exists())

    def test_foreign_rows_cannot_be_pulled_in(self):
        mine, foreign = make_content("guides", self.author), make_content("guides", self.other_author)
        theirs = foreign.sections.first()
        url, data = self.open(mine)
        for changes in (
            {"section": [str(theirs.pk)], f"section-{theirs.pk}-title": "Stolen"},
            {f"section-{mine.sections.first().pk}-item": [str(theirs.items.first().pk)]},
            {"section": ["0"]}, {"section": ["-1"]}, {"section": ["new-<x>"]},
        ):
            with self.subTest(changes=changes):
                self.assertEqual(self.client.post(url, {**data, **changes}).status_code, 400)
        self.assertEqual(text_of(theirs).title, "Section 1 en")
        self.assertEqual(foreign.sections.count(), 2)

    def test_only_public_pages_can_be_linked(self):
        obj = make_content("guides", self.author)
        section = obj.sections.first()
        item = section.items.first()
        public = make_published("prompts", self.other_author, self.editor, title="Public one")
        draft = make_content("prompts", self.other_author, title="Hidden one")
        url, data = self.open(obj)
        prefix = f"section-{section.pk}-item-{item.pk}"
        response = self.client.post(url, {**data, f"{prefix}-url": "", f"{prefix}-target": f"prompt:{draft.pk}"})
        self.assertEqual(response.status_code, 422)
        self.assertNotContains(response, "Hidden one", status_code=422)
        self.client.post(url, {**data, f"{prefix}-url": "", f"{prefix}-target": f"prompt:{public.pk}"})
        item = type(item).objects.get(pk=item.pk)
        self.assertEqual((item.kind, item.content_object), ("prompt", public))

    def test_link_search_finds_public_pages_only(self):
        make_published("guides", self.other_author, self.editor, title="Findable")
        make_content("guides", self.other_author, title="Findable secret")
        url = reverse("studio:link_targets")
        results = self.client.get(url, {"q": "Findable", "content": "en"}).json()["results"]
        self.assertEqual([entry["title"] for entry in results], ["Findable en"])
        self.assertEqual(self.client.get(url, {"q": "Findable", "content": "de"}).json()["results"], [])

    def test_unsafe_link_addresses_are_refused(self):
        obj = make_content("guides", self.author)
        section = obj.sections.first()
        name = f"section-{section.pk}-item-{section.items.first().pk}-url"
        url, data = self.open(obj)
        for address in ("javascript:alert(1)", "data:text/html,x", "ftp://example.com/"):
            with self.subTest(address=address):
                self.assertEqual(self.client.post(url, {**data, name: address}).status_code, 422)

    def test_starter_setting_and_categories(self):
        category = Category.objects.create()
        category.create_translation("en", name="Topic", slug="topic")
        obj = make_content("guides", self.author)
        url, data = self.open(obj)
        self.client.post(url, {**data, "settings-is_starter": "on", "settings-categories": [str(category.pk)]})
        obj = fresh(obj)
        self.assertTrue(obj.is_starter)
        self.assertEqual(list(obj.categories.all()), [category])


class ComparisonRowTests(EditingTestCase):
    def test_add_reorder_and_remove_tools(self):
        tools = [make_tool(name) for name in ("One", "Two", "Three")]
        obj = make_content("comparisons", self.author, tools=tools[:2], languages=("en", "de"))
        first, second = obj.tool_entries.order_by("position")
        url, data = self.open(obj)
        data["entry"] = ["new-x", str(second.pk), str(first.pk)]
        data |= {"entry-new-x-tool": str(tools[2].pk), "entry-new-x-label": "Fresh"}
        self.assertEqual(self.client.post(url, data).status_code, 302)
        entries = list(fresh(obj).tool_entries.order_by("position"))
        self.assertEqual([entry.tool for entry in entries], [tools[2], tools[1], tools[0]])
        self.assertEqual(text_of(entries[1], "de").label, "Label 1 de")
        self.assertEqual([entry.pk for entry in entries[1:]], [second.pk, first.pk])

        url, data = self.open(obj)
        data["entry"] = data["entry"][:1]
        self.client.post(url, data)
        self.assertEqual([entry.tool for entry in fresh(obj).tool_entries.all()], [tools[2]])

    def test_the_same_tool_twice_is_refused(self):
        tool = make_tool()
        obj = make_content("comparisons", self.author, tools=[tool])
        url, data = self.open(obj)
        data["entry"] += ["new-x"]
        self.assertEqual(self.client.post(url, {**data, "entry-new-x-tool": str(tool.pk)}).status_code, 422)

    def test_foreign_entries_are_refused(self):
        obj, foreign = make_content("comparisons", self.author), make_content("comparisons", self.other_author)
        url, data = self.open(obj)
        entry = foreign.tool_entries.first()
        self.assertEqual(self.client.post(url, {**data, "entry": [str(entry.pk)]}).status_code, 400)
        self.assertEqual(foreign.tool_entries.count(), 2)


class StatusAfterEditingTests(EditingTestCase):
    def test_any_real_change_reopens_reviewed_or_published_content(self):
        for key in MODELS:
            for obj in (
                make_submitted(key, self.author),
                act(make_submitted(key, self.author), (APPROVE, self.editor)),
                make_published(key, self.author, self.editor),
            ):
                with self.subTest(type=key, status=obj.status):
                    edit(self.client, obj)
                    self.assertEqual(fresh(obj).status, obj.status, "saving without changes keeps the status")
                    edit(self.client, obj, title="Changed")
                    after = fresh(obj)
                    self.assertEqual(after.status, "draft")
                    self.assertIsNone(after.review_revision_id)
                    self.assertIsNone(after.approved_revision_id)
                    self.assertEqual(after.live_i18n, obj.live_i18n)

    def test_changing_only_a_nested_row_reopens_too(self):
        guide = make_published("guides", self.author, self.editor)
        url, data = self.open(guide)
        self.client.post(url, {**data, f"section-{guide.sections.first().pk}-title": "Other"})
        self.assertEqual(fresh(guide).status, "draft")

    def test_public_page_shows_the_published_version_until_the_next_publication(self):
        """Text, structure, relations - for every type."""
        extra = make_tool("Unpublished tool")
        for key in MODELS:
            tools = (make_tool("Published tool"),)
            obj = make_published(key, self.author, self.editor, tools=tools)
            public = obj.get_absolute_url(language="en")
            with self.subTest(type=key):
                before = self.client_class().get(public)
                self.assertContains(before, "First title en")
                url, data = self.open(obj)
                data |= {"text-title": "SECRET title", "text-body": "<p>SECRET body</p>",
                         "text-intro": "<p>SECRET intro</p>", "text-outro": "<p>SECRET outro</p>",
                         "text-persona": "SECRET persona", "text-slug": f"secret-{key}"}
                if key == "guides":
                    data["section"] = [*data["section"][1:], "new-s"]
                    data["section-new-s-title"] = "SECRET section"
                elif key == "comparisons":
                    data["entry"] = ["new-s"]
                    data |= {"entry-new-s-tool": str(extra.pk), "entry-new-s-label": "SECRET"}
                if "settings-tools" in data:
                    data["settings-tools"] = [str(extra.pk)]
                self.assertEqual(self.client.post(url, data).status_code, 302)

                after = self.client_class().get(public)
                self.assertEqual(after.status_code, 200)
                self.assertNotContains(after, "SECRET")
                self.assertNotContains(after, "Unpublished tool")
                self.assertContains(after, "First title en")
                if key == "guides":
                    self.assertContains(after, "Section 1 en")
                self.assertEqual(self.client_class().get(public.replace(public.rstrip("/").rsplit("/", 1)[1], f"secret-{key}")).status_code, 404)
                for page in (public.rsplit("/", 2)[0] + "/", "/sitemap.xml", "/en/search/?q=SECRET"):
                    self.assertNotIn("secret-", self.client_class().get(page).content.decode())


class ListTests(EditingTestCase):
    def test_lists_show_own_content_only(self):
        make_content("guides", self.author, title="Mine")
        make_content("guides", self.other_author, title="Theirs")
        for params in ({}, {"q": "Theirs"}, {"author": str(self.other_author.pk)}, {"scope": "all"}):
            with self.subTest(params=params):
                self.assertNotContains(self.client.get(reverse("studio:content"), params), "Theirs en")
        self.assertContains(signed_in(self.admin).get(reverse("studio:content"), {"scope": "all"}), "Theirs en")

    def test_filters_and_paging(self):
        for number in range(23):
            make_content("prompts", self.author, title=f"Prompt {number:02d}", children=False)
        make_submitted("guides", self.author, title="Waiting")
        url = reverse("studio:content")
        page = self.client.get(url, {"status": "review"})
        self.assertContains(page, "Waiting en")
        self.assertNotContains(page, "Prompt 01")
        self.assertContains(self.client.get(url, {"page": "2"}), "Prompt 00")
        for odd in ({"page": "abc"}, {"page": "999"}, {"status": "nope"}, {"q": "\x00%_'"}, {"sort": "author__password"}):
            with self.subTest(params=odd):
                self.assertEqual(self.client.get(url, odd).status_code, 200)

    def test_dashboard_numbers_match_the_lists_they_link_to(self):
        make_content("guides", self.author)
        make_submitted("prompts", self.author)
        make_published("usecases", self.author, self.editor)
        make_content("guides", self.other_author)
        page = html.fromstring(self.client.get(reverse("studio:dashboard")).content.decode())
        stats = page.xpath("//a[contains(@class, 'studio-stat')]")
        self.assertGreaterEqual(len(stats), 5)
        for stat in stats:
            number = int(stat.xpath(".//*[contains(@class, 'studio-stat-number')]")[0].text_content())
            listed = self.client.get(reverse("studio:content") + "?" + stat.get("href").partition("?")[2])
            rows = html.fromstring(listed.content.decode()).xpath("//*[contains(@class, 'studio-row-title')]")
            with self.subTest(link=stat.get("href")):
                self.assertEqual(number, len(rows))

    def test_number_of_queries_does_not_grow_with_the_list(self):
        def count():
            with CaptureQueriesContext(connection) as queries:
                self.client.get(reverse("studio:content"))
            return len(queries)

        for key in MODELS:
            make_content(key, self.author, children=False)
        few = count()
        for key in MODELS:
            for _ in range(3):
                make_content(key, self.author, children=False)
        self.assertLessEqual(count(), few)

    def test_archived_content_is_found_through_its_filter(self):
        obj = act(make_content("guides", self.author, title="Old"), ("archive", self.author))
        self.assertEqual(obj.status, "archived")
        self.assertContains(self.client.get(reverse("studio:content"), {"status": "archived"}), "Old en")


class LanguageStateTests(EditingTestCase):
    def test_missing_language_is_visible_and_never_public(self):
        obj = make_published("prompts", self.author, self.editor)
        response = self.client.get(url_for("content_edit", obj))
        self.assertContains(response, "missing")
        self.assertEqual(self.client.get(url_for("public_page", obj, "en")).status_code, 302)
        self.assertIn("/studio/", self.client.get(url_for("public_page", obj, "de")).url)
        add_text(obj, "de", title="Entwurf", slug="entwurf", intro="", body="")
        self.assertIn("/studio/", self.client.get(url_for("public_page", obj, "de")).url)
        self.assertEqual(self.client_class().get("/de/prompts/entwurf/").status_code, 404)

    def test_interface_and_content_language_are_independent(self):
        obj = make_content("guides", self.author, languages=("en", "de"))
        german_ui = f"/de/studio/content/guides/{obj.pk}/?content=en"
        response = self.client.get(german_ui)
        self.assertContains(response, "Speichern")
        self.assertEqual(form_data(response)["text-title"], ["First title en"])


class LinkTargetTypeTests(EditingTestCase):
    def test_saved_link_to_content_that_went_offline_survives_other_edits(self):
        target = make_published("prompts", self.other_author, self.editor)
        obj = make_content("guides", self.author)
        item = obj.sections.first().items.first()
        type(item).objects.filter(pk=item.pk).update(
            kind="prompt", url="", content_type=ContentType.objects.get_for_model(target), object_id=target.pk
        )
        act(target, ("archive", self.other_author))
        self.assertEqual(edit(self.client, obj, title="Unrelated").status_code, 302)
        self.assertEqual(type(item).objects.get(pk=item.pk).object_id, target.pk)


class TimestampTests(EditingTestCase):
    def test_editing_moves_the_change_date_but_not_the_publication_date(self):
        obj = make_published("usecases", self.author, self.editor)
        start = timezone.now()
        edit(self.client, obj, title="Later")
        after = fresh(obj)
        self.assertGreater(after.updated_at, start)
        self.assertEqual(after.published_at, obj.published_at)
