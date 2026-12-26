"""History, restore and recovery of deleted content."""
from django.test import TestCase
from django.urls import reverse
from django.utils import translation

from core.editorial_revisions import history
from studio.tests.helpers import (
    MODELS,
    edit,
    form_data,
    fresh,
    make_content,
    make_people,
    make_published,
    public_url,
    signed_in,
    text_of,
    url_for,
)


class RevisionTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        make_people(cls)

    def setUp(self):
        translation.activate("en")
        self.client.force_login(self.author)

    def restore(self, client, obj, version):
        url = url_for("content_version", obj, version.pk)
        (token,) = [
            value for value in form_data(client.get(url), "restore-form")["token"]
        ]
        return client.post(url, {"token": token})


class RestoreTests(RevisionTestCase):
    def test_brings_back_text_and_structure_in_every_language(self):
        for key in MODELS:
            obj = make_content(key, self.author, languages=("en", "de"))
            first = history(obj).first()
            url = f"{url_for('content_edit', obj)}?content=en"
            data = form_data(self.client.get(url))
            for name in ("section", "entry"):
                if name in data:
                    data[name] = data[name][1:]
            self.client.post(url, {**data, "text-title": "Newer"})
            edit(self.client, obj, "de", title="Neuer")
            with self.subTest(type=key):
                page = self.client.get(url_for("content_version", obj, first.pk))
                self.assertContains(page, "First title en")
                self.restore(self.client, obj, first)
                obj = fresh(obj)
                self.assertEqual((text_of(obj).title, text_of(obj, "de").title), ("First title en", "First title de"))
                if key == "guides":
                    self.assertEqual([text_of(s, "de").title for s in obj.sections.order_by("order")],
                                     ["Section 1 de", "Section 2 de"])
                    self.assertEqual(obj.sections.first().items.count(), 1)
                if key == "comparisons":
                    self.assertEqual([text_of(e).label for e in obj.tool_entries.order_by("position")],
                                     ["Label 0 en", "Label 1 en"])

    def test_restoring_never_changes_what_is_public_or_whose_it_is(self):
        """An old revision stores status, author and live data as well. None
        of it may come back with the text."""
        for key in MODELS:
            obj = make_content(key, self.author)
            draft_version = history(obj).first()
            obj = make_published(key, self.author, self.editor, title="Public")
            published_version = history(obj).first()
            edit(self.client, obj, title="Working copy")
            before = fresh(obj)
            with self.subTest(type=key):
                self.restore(self.client, obj, published_version)
                after = fresh(obj)
                self.assertEqual(after.status, "draft")
                self.assertEqual(text_of(after).title, "Public en")
                for name in ("author_id", "live_i18n", "live_structure", "published_at", "is_published"):
                    self.assertEqual(getattr(after, name), getattr(before, name), name)
                self.assertIsNone(after.approved_revision_id)
                # A version of other content is not a version of this one.
                url = url_for("content_version", obj, draft_version.pk)
                self.assertEqual(self.client.get(url).status_code, 404)
                self.assertEqual(self.client.post(url, {"token": "x"}).status_code, 404)

    def test_outdated_restore_page_is_refused(self):
        obj = make_content("prompts", self.author)
        version = history(obj).first()
        edit(self.client, obj, title="One")
        url = url_for("content_version", obj, version.pk)
        data = form_data(self.client.get(url), "restore-form")
        edit(self.client, obj, title="Two")
        self.client.post(url, data)
        self.assertEqual(text_of(obj).title, "Two")

    def test_history_names_people_and_events(self):
        obj = make_published("guides", self.author, self.editor)
        page = self.client.get(url_for("content_history", obj))
        for text in ("Created", "Submitted for review", "Approved", "Published", "Eda Editor"):
            self.assertContains(page, text)


class DeleteAndRecoverTests(RevisionTestCase):
    def test_deleted_content_can_be_recovered_as_a_draft(self):
        admin = signed_in(self.admin)
        for key, model in MODELS.items():
            obj = make_published(key, self.author, self.editor, languages=("en", "de"))
            public = public_url(obj)
            with self.subTest(type=key):
                admin.post(url_for("content_delete", obj))
                self.assertFalse(model.objects.filter(pk=obj.pk).exists())
                self.assertEqual(self.client_class().get(public).status_code, 404)

                self.assertNotContains(signed_in(self.other_author).get(reverse("studio:deleted")), "First title")
                page = self.client.get(reverse("studio:deleted"))
                self.assertContains(page, "First title")
                (link,) = {part.split('"')[0] for part in page.content.decode().split('action="')
                           if part.startswith(f"/en/studio/content/deleted/{key}/")}
                self.assertEqual(signed_in(self.other_author).post(link).status_code, 404)
                self.assertEqual(self.client.post(link).status_code, 302)
                recovered = model.objects.get()
                self.assertEqual((recovered.status, recovered.author, recovered.is_published), ("draft", self.author, False))
                self.assertEqual(text_of(recovered, "de").title, "First title de")
                if key == "guides":
                    self.assertEqual(recovered.sections.count(), 2)
                if key == "comparisons":
                    self.assertEqual(recovered.tool_entries.count(), 2)
                self.assertEqual(self.client_class().get(public).status_code, 404)
                self.assertEqual(self.client.post(link).status_code, 404, "only once")

    def test_language_version_removal_is_for_admins_and_keeps_the_last(self):
        admin = signed_in(self.admin)
        for key in MODELS:
            obj = make_content(key, self.author, languages=("en", "de"))
            url = url_for("translation_delete", obj, "de")
            data = form_data(admin.get(url_for("content_edit", obj)), "translation-form")
            with self.subTest(type=key):
                self.assertEqual(self.client.post(url, data).status_code, 404)
                admin.post(url, data)
                self.assertEqual(list(fresh(obj).get_available_languages()), ["en"])
                data = form_data(admin.get(url_for("content_edit", obj)), "translation-form")
                admin.post(url_for("translation_delete", obj, "en"), data)
                self.assertEqual(list(fresh(obj).get_available_languages()), ["en"])

    def test_removed_language_goes_offline_and_returns_only_by_publication(self):
        admin = signed_in(self.admin)
        for key in MODELS:
            obj = make_published(key, self.author, self.editor, languages=("en", "de"))
            english, german = public_url(obj), public_url(obj, "de")
            data = form_data(admin.get(url_for("content_edit", obj)), "translation-form")
            admin.post(url_for("translation_delete", obj, "de"), data)
            with self.subTest(type=key):
                self.assertEqual(self.client_class().get(english).status_code, 200)
                self.assertEqual(self.client_class().get(german).status_code, 404)
                self.restore(self.client, obj, history(obj)[1])
                self.assertEqual(text_of(obj, "de").title, "First title de")
                self.assertEqual(self.client_class().get(german).status_code, 404)

    def test_restoring_an_older_version_never_removes_a_language(self):
        obj = make_content("guides", self.author)
        first = history(obj).first()
        edit(self.client, obj, "de", title="Später ergänzt")
        self.restore(self.client, obj, first)
        self.assertEqual(text_of(obj, "de").title, "Später ergänzt")
