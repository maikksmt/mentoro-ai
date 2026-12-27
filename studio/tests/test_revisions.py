"""History, restore and recovery of deleted content."""
import json

from django.contrib.contenttypes.models import ContentType
from django.test import TestCase
from django.urls import reverse
from django.utils import translation
from taggit.models import Tag

from catalog.models import Category
from compare.models import ComparisonToolEntry
from core.editorial_content import editing
from core.editorial_payload import build_editorial_payload, translated_field_names
from core.editorial_revisions import history, payload_from_version, unrecorded_parts
from guides.models import GuideItem, GuideSection
from studio.tests.helpers import (
    APPROVE,
    MODELS,
    PUBLISH,
    SUBMIT,
    act,
    add_text,
    edit,
    form_data,
    fresh,
    make_content,
    make_people,
    make_published,
    make_tool,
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


class ExactRestoreTests(RevisionTestCase):
    """A restored draft is the old one, not a mixture of old and new."""

    def content_of(self, obj):
        """The payload without ids: a deleted row comes back as a new one."""
        def strip(value):
            if isinstance(value, dict):
                return {name: strip(part) for name, part in value.items() if name != "id"}
            return [strip(part) for part in value] if isinstance(value, list) else value
        return strip(build_editorial_payload(fresh(obj)))

    def restore_first(self, obj, change):
        """Run ``change`` in the editor's session, then restore what was there
        before. Returns the content as it was."""
        before, version = self.content_of(obj), history(obj).first()
        with editing(obj, actor=self.author, comment="later") as session:
            change(session.obj)
            session.obj.save()
        self.assertNotEqual(self.content_of(obj), before)
        self.restore(self.client, obj, version)
        return before

    def test_everything_added_later_is_gone_from_the_draft(self):
        def add_everything(draft):
            nested = [*draft.sections.all(), *GuideItem.objects.filter(section__guide=draft)] \
                if hasattr(draft, "sections") else [*getattr(draft, "tool_entries", draft.tools.none()).all()]
            for number, obj in enumerate([draft, *nested]):
                names = {name for name in translated_field_names(type(obj))} & {"title", "label"}
                extra = {"slug": f"spaeter-{draft._meta.model_name}"} if obj is draft else {}
                add_text(obj, "de", **{name: f"Später {number}" for name in names}, **extra)
            if hasattr(draft, "sections"):
                section = GuideSection.objects.create(guide=draft, order=7)
                add_text(section, "en", title="Later section", body="")
                item = GuideItem.objects.create(
                    section=draft.sections.first(), kind="external", url="https://example.com/later", order=7)
                add_text(item, "en", title="Later link", teaser="")
                draft.is_starter = True
                draft.categories.add(Category.objects.create())
            if hasattr(draft, "tool_entries"):
                entry = ComparisonToolEntry.objects.create(comparison=draft, tool=make_tool(), position=7)
                add_text(entry, "en", label="Later entry", summary="")
            else:
                draft.tools.add(make_tool())
            if hasattr(draft, "tags"):
                draft.tags.add("later")

        for key in MODELS:
            obj = make_content(key, self.author)
            with self.subTest(type=key):
                self.assertEqual(self.restore_first(obj, add_everything), self.content_of(obj))
                self.assertEqual(list(fresh(obj).get_available_languages()), ["en"])

    def test_everything_removed_later_is_back_in_its_old_order(self):
        def empty(draft):
            text_of(draft, "de").delete()
            for name in ("sections", "tool_entries"):
                if hasattr(draft, name):
                    getattr(draft, name).all().delete()
            if not hasattr(draft, "tool_entries"):
                draft.tools.clear()
            if hasattr(draft, "tags"):
                draft.tags.clear()

        for key in MODELS:
            tools = (make_tool("Zebra"), make_tool("Alpha"))
            obj = make_content(key, self.author, languages=("en", "de"), tools=tools)
            if key == "prompts":
                with editing(obj, actor=self.author, comment="tags") as session:
                    session.obj.tags.set(["one", "two"])
            with self.subTest(type=key):
                before = self.restore_first(obj, empty)
                self.assertEqual(before, self.content_of(obj))
                if key == "comparisons":
                    self.assertEqual([entry.tool for entry in fresh(obj).tool_entries.order_by("position")], list(tools))

    def test_reordering_is_undone(self):
        def reverse_order(draft):
            rows = list(draft.sections.order_by("order"))
            for number, row in enumerate(rows[::-1]):
                draft.sections.filter(pk=row.pk).update(order=100 + number)

        obj = make_content("guides", self.author)
        before = self.restore_first(obj, reverse_order)
        self.assertEqual(before, self.content_of(obj))

    def test_deliberately_empty_parts_are_restored_as_empty(self):
        guide = make_content("guides", self.author, children=False)
        comparison = make_content("comparisons", self.author, children=False)
        prompt = make_content("prompts", self.author)
        for obj, change in (
            (guide, lambda draft: add_text(GuideSection.objects.create(guide=draft, order=0), "en", title="New", body="")),
            (comparison, lambda draft: ComparisonToolEntry.objects.create(comparison=draft, tool=make_tool(), position=0)),
            (prompt, lambda draft: draft.tags.set(["new"])),
        ):
            version = history(obj).first()
            self.assertEqual(unrecorded_parts(payload_from_version(version), build_editorial_payload(obj)), [])
            with self.subTest(type=obj._meta.label):
                self.assertEqual(self.restore_first(obj, change), self.content_of(obj))

    def make_legacy(self, obj, *, fields, models=()):
        """Turn the newest revision into one from an older release: those root
        columns did not exist, and rows of ``models`` were not followed."""
        version = history(obj).first()
        data = json.loads(version.serialized_data)
        for name in fields:
            data[0]["fields"].pop(name)
        version.serialized_data = json.dumps(data)
        version.save()
        for model in models:
            version.revision.version_set.filter(content_type=ContentType.objects.get_for_model(model)).delete()
        return version

    def test_parts_an_old_revision_never_recorded_are_kept_and_named(self):
        everything = ("review_payload_fingerprint", "live_structure")
        section_text, entry_text = GuideSection._parler_meta.root_model, ComparisonToolEntry._parler_meta.root_model
        item_text = GuideItem._parler_meta.root_model
        cases = (
            ("guides", (GuideSection, section_text, GuideItem, item_text), "sections and links"),
            ("guides", (section_text, GuideItem, item_text), "links in sections"),
            ("comparisons", (ComparisonToolEntry, entry_text), "compared tools"),
            ("comparisons", (entry_text,), "texts of sections and compared tools"),
        )
        for key, missing, notice in cases:
            obj = make_content(key, self.author)
            version = self.make_legacy(obj, fields=everything, models=missing)
            edit(self.client, obj, title="Newer")
            nested = {name: self.content_of(obj)[name] for name in ("sections", "entries") if name in self.content_of(obj)}
            with self.subTest(type=key, missing=notice):
                self.assertContains(self.client.get(url_for("content_version", obj, version.pk)), notice)
                self.restore(self.client, obj, version)
                after = self.content_of(obj)
                self.assertEqual(text_of(obj).title, "First title en")
                self.assertEqual({name: after[name] for name in nested}, nested)

    def test_tags_from_before_they_were_recorded_are_kept(self):
        obj = make_content("prompts", self.author)
        version = self.make_legacy(obj, fields=("live_structure",))
        with editing(obj, actor=self.author, comment="later") as session:
            session.obj.tags.set(["kept"])
        edit(self.client, obj, title="Newer")
        self.restore(self.client, obj, version)
        self.assertEqual((text_of(obj).title, list(fresh(obj).tags.names())), ("First title en", ["kept"]))

    def test_deleted_references_are_announced_and_left_out(self):
        gone, stays = make_tool("Gone"), make_tool("Stays")
        category = Category.objects.create()
        guide = make_content("guides", self.author, tools=(gone, stays))
        with editing(guide, actor=self.author, comment="setup") as session:
            session.obj.categories.set([category])
            item = session.obj.sections.first().items.first()
            item.url, item.content_object = "", gone
            item.save()
        comparison = make_content("comparisons", self.author, tools=(gone, stays))
        prompt = make_content("prompts", self.author)
        with editing(prompt, actor=self.author, comment="setup") as session:
            session.obj.tags.set(["gone", "renamed"])
        versions = {obj: history(obj).first() for obj in (guide, comparison, prompt)}
        for obj in versions:
            edit(self.client, obj, title="Newer")
        ComparisonToolEntry.objects.filter(tool=gone).delete()
        gone.delete()
        category.delete()
        Tag.objects.get(name="gone").delete()
        Tag.objects.filter(name="renamed").update(name="new name")

        for obj, notices in ((guide, ("1 tool", "1 category", "1 linked page")), (comparison, ("1 tool",)), (prompt, ("1 tag",))):
            page = self.client.get(url_for("content_version", obj, versions[obj].pk))
            for notice in notices:
                self.assertContains(page, notice)
            self.assertEqual(self.restore(self.client, obj, versions[obj]).status_code, 302)
            self.assertEqual(text_of(obj).title, "First title en")
        self.assertEqual(list(guide.tools.all()), [stays])
        self.assertEqual([entry.tool for entry in comparison.tool_entries.all()], [stays])
        self.assertEqual(list(fresh(prompt).tags.names()), ["new name"])
        self.assertEqual(self.client.get(url_for("content_edit", guide)).status_code, 200)

    def test_removing_a_language_by_restoring_leaves_it_online(self):
        for key in MODELS:
            translation.activate("en")  # the German page left German active
            obj = make_published(key, self.author, self.editor)
            english_only = history(obj).first()
            with editing(obj, actor=self.author, comment="later") as session:
                extra = {"persona": "P"} if key == "usecases" else {}
                add_text(session.obj, "de", title="Deutsch", slug=f"deutsch-{key}", intro="", body="<p>x</p>", **extra)
            act(obj, (SUBMIT, self.author), (APPROVE, self.editor), (PUBLISH, self.author))
            german = public_url(fresh(obj), "de")
            with self.subTest(type=key):
                page = self.client.get(url_for("content_version", obj, english_only.pk))
                self.assertContains(page, "removed from the draft: German")
                self.restore(self.client, obj, english_only)
                self.assertEqual(list(fresh(obj).get_available_languages()), ["en"])
                self.assertEqual(self.client.get(german).status_code, 200)
                act(obj, (SUBMIT, self.author), (APPROVE, self.editor), (PUBLISH, self.author))
                self.assertEqual(self.client.get(german).status_code, 404)

    def test_unrecorded_current_state_is_saved_first(self):
        """A change made outside the Studio is in no revision. Restoring must
        not be the moment it is lost."""
        obj = make_content("prompts", self.author)
        version = history(obj).first()
        row = text_of(obj)
        row.title = "Changed by a script"
        row.save()
        self.restore(self.client, obj, version)
        self.assertEqual(text_of(obj).title, "First title en")
        kept = history(obj)[1]
        self.assertEqual(payload_from_version(kept)["translations"][0]["title"], "Changed by a script")
        self.restore(self.client, obj, kept)
        self.assertEqual(text_of(obj).title, "Changed by a script")

    def test_restoring_the_current_state_changes_nothing(self):
        for key in MODELS:
            obj = make_published(key, self.author, self.editor)
            count = history(obj).count()
            with self.subTest(type=key):
                self.restore(self.client, obj, history(obj).first())
                self.assertEqual((fresh(obj).status, history(obj).count()), ("published", count))


class DeleteAndRecoverTests(RevisionTestCase):
    def test_deleted_content_can_be_recovered_as_a_draft(self):
        admin = signed_in(self.admin)
        for key, model in MODELS.items():
            obj = make_published(key, self.author, self.editor, languages=("en", "de"))
            public = public_url(obj)
            with self.subTest(type=key):
                admin.post(url_for("content_delete", obj), form_data(admin.get(url_for("content_delete", obj)), "delete-form"))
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

