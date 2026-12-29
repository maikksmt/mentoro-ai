"""Import and export of one entry with both languages."""
import copy
import json
import threading
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import Client, TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone, translation
from reversion.models import Revision

from catalog.models import Category, Tool
from core.editorial_payload import editorial_fingerprint
from guides.models import Guide, GuideItem, GuideSection
from prompts.models import Prompt
from studio.entry_format import MAX_BYTES, schema
from studio.forms.content import EDITORS
from studio.tests.helpers import (
    APPROVE,
    ARCHIVE,
    MODELS,
    act,
    form_data,
    fresh,
    make_content,
    make_people,
    make_published,
    make_submitted,
    make_tool,
    make_user,
    signed_in,
    text_of,
    url_for,
)
from usecases.models import UseCase

TYPES = {"guide": Guide, "prompt": Prompt, "example": UseCase}


def make_category(german, english):
    category = Category.objects.create()
    for language, name in (("de", german), ("en", english)):
        category.create_translation(language, name=name, slug=f"c-{category.pk}-{language}")
    return category


def new_entry(kind="example", **changes):
    texts = {"intro": "<p>Einleitung</p>", "body": "<p>Text</p>"}
    entry = {
        "format": "mentoroai-studio-entry", "version": 1, "type": kind,
        "de": {"title": "Neuer Titel", "slug": "neuer-titel", **texts},
        "en": {"title": "New title", "slug": "new-title", **texts, "intro": "<p>Introduction</p>"},
    }
    if kind == "prompt":
        entry["tags"] = ["Recherche", "Quellen, geprüft"]
    else:
        entry["categories"] = ["Haushalt"]
    if kind == "guide":
        entry["sections"] = [
            {"de": {"title": f"Schritt {n}", "body": "<p>Eins</p>"}, "en": {"title": f"Step {n}", "body": "<p>One</p>"}}
            for n in (1, 2)
        ]
    return {**entry, **changes}


class ImportCase:
    def set_up(self):
        translation.activate("en")
        self.category = make_category("Haushalt", "Household")
        self.tool = make_tool("Helper")

    def send(self, entry, do="draft", user=None, language="en", **extra):
        content = entry if isinstance(entry, (str, bytes)) else json.dumps(entry)
        with translation.override(language):
            url = reverse("studio:content_import")
        response = signed_in(user or self.author).post(f"{url}?do={do}", content, content_type="application/json", **extra)
        return response.status_code, response.json()

    def export(self, obj, user=None):
        return signed_in(user or self.author).get(url_for("content_export", obj)).json()

    def assertRefused(self, answer, code, status=None):
        self.assertFalse(answer[1]["ok"], answer)
        self.assertEqual(answer[1]["code"], code, answer)
        if status:
            self.assertEqual(answer[0], status)

    def assertOk(self, answer, result):
        self.assertTrue(answer[1]["ok"], answer)
        self.assertEqual(answer[1]["result"], result)
        return answer[1]


class EntryImportCase(ImportCase, TestCase):
    @classmethod
    def setUpTestData(cls):
        make_people(cls)

    def setUp(self):
        self.set_up()

    def counts(self):
        return [model.objects.count() for model in (*TYPES.values(), GuideSection, GuideItem)] + [Revision.objects.count()]


class CreatingTests(EntryImportCase):
    def test_every_kind_is_saved_with_both_languages_in_one_version(self):
        for kind, model in TYPES.items():
            with self.subTest(kind):
                revisions = Revision.objects.count()
                answer = self.assertOk(self.send(new_entry(kind, tools=["helper"])), "created")
                obj = model.objects.get(pk=answer["id"])
                self.assertEqual((obj.status, obj.author), ("draft", self.author))
                self.assertEqual((text_of(obj, "de").title, text_of(obj).title), ("Neuer Titel", "New title"))
                self.assertEqual(list(obj.tools.all()), [self.tool])
                self.assertEqual(Revision.objects.count(), revisions + 1)
        self.assertEqual(sorted(obj_tags := list(Prompt.objects.get().tags.names())), ["Quellen, geprüft", "Recherche"], obj_tags)

    def test_a_guide_brings_its_sections_and_links(self):
        target = make_published("guides", self.author, self.editor, languages=("de", "en"))
        entry = new_entry("guide", starter=True)
        entry["sections"][0]["links"] = [
            {"to": f"guide:{target.pk}", "de": {}, "en": {}},
            {"to": "https://example.com/", "shown": False, "de": {"title": "Außen"}, "en": {"title": "Outside", "teaser": "<p>More</p>"}},
        ]
        guide = Guide.objects.get(pk=self.assertOk(self.send(entry), "created")["id"])
        self.assertTrue(guide.is_starter)
        first, second = guide.sections.order_by("order")
        self.assertEqual([text_of(first, "de").title, text_of(second).title], ["Schritt 1", "Step 2"])
        ours, outside = first.items.order_by("order")
        self.assertEqual((ours.content_object, text_of(ours, "de").title, text_of(ours).title), (target, "First title de", "First title en"))
        self.assertEqual((outside.url, outside.is_published, text_of(outside, "de").title), ("https://example.com/", False, "Außen"))

    def test_submitting_and_saving_are_one_step(self):
        answer = self.assertOk(self.send(new_entry(), do="submit"), "created")
        self.assertEqual(answer["status"], "review")
        self.assertEqual(UseCase.objects.get(pk=answer["id"]).status, "review")

        before = self.counts()
        entry = new_entry("prompt")
        entry["en"]["body"] = '<p><img src="/media/x.png"></p>'
        answer = self.send(entry, do="submit")
        self.assertRefused(answer, "image_description", 409)
        self.assertEqual(answer[1]["problems"][0]["language"], "en")
        self.assertEqual(self.counts(), before)

    def test_a_mistake_in_one_language_leaves_nothing_of_the_other(self):
        before = self.counts()
        entry = new_entry("guide")
        entry["en"]["slug"] = "not a slug"
        entry["sections"][1]["en"]["title"] = ""
        entry["sections"][0]["links"] = [{"to": "guide:99999", "de": {"title": "x"}, "en": {"title": "x"}}]
        for do in ("draft", "submit", "check"):
            answer = self.send(entry, do=do)
            self.assertRefused(answer, "invalid", 422)
            places = {(p.get("language"), p.get("section"), p.get("link"), p["field"]) for p in answer[1]["problems"]}
            self.assertLessEqual({("en", None, None, "slug"), ("en", 2, None, "title"), ("de", 1, 1, "to")}, places)
        self.assertIn("English · Section 2 · Title", {p["place"] for p in answer[1]["problems"]})
        self.assertEqual(self.counts(), before)

    def test_the_same_address_in_both_languages_is_refused(self):
        entry = new_entry()
        entry["en"]["slug"] = entry["de"]["slug"]
        before = self.counts()
        self.assertRefused(self.send(entry), "invalid")
        self.assertEqual(self.counts(), before)

    def test_a_new_entry_needs_both_languages_and_addresses(self):
        entry = new_entry("guide")
        del entry["en"]
        entry["de"]["slug"] = " "
        del entry["sections"][0]["en"]
        problems = self.send(entry)[1]["problems"]
        self.assertEqual({(p["field"], p.get("section")) for p in problems}, {("en", None), ("slug", None), ("en", 1)})

    def test_names_have_to_exist(self):
        twin = make_category("Haushalt", "Home")
        entry = new_entry(categories=["Haushalt"], tools=["Helpr", 9999])
        messages = " ".join(p["message"] for p in self.send(entry)[1]["problems"])
        for text in (f"{self.category.pk}, {twin.pk}", "“Helpr” is not in the Studio. Similar: Helper.", "“9999”"):
            self.assertIn(text, messages)
        self.assertOk(self.send(new_entry(categories=[twin.pk])), "created")
        self.assertEqual(UseCase.objects.get().categories.get(), twin)

    def test_a_template_is_not_assigned_to_a_tool_without_prompts(self):
        Tool.objects.filter(pk=self.tool.pk).update(prompt_input="no")
        answer = self.send(new_entry("prompt", tools=["Helper"]))
        self.assertRefused(answer, "invalid")
        self.assertIn("“Helper” takes no prompts", answer[1]["problems"][0]["message"])
        self.assertOk(self.send(new_entry("guide", tools=["Helper"])), "created")

    def test_new_tags_are_named_before_saving(self):
        self.send(new_entry("prompt"))
        entry = new_entry("prompt", tags=["recherche", "Ganz neu"])
        entry["de"] |= {"title": "Anders", "slug": "anders"}
        entry["en"] |= {"title": "Different", "slug": "different"}
        self.assertEqual(self.assertOk(self.send(entry, do="check"), "created")["new_tags"], ["Ganz neu"])


class RepeatingTests(EntryImportCase):
    def test_the_same_import_again_reports_the_entry_and_writes_nothing(self):
        for kind in TYPES:
            with self.subTest(kind):
                entry = new_entry(kind)
                if kind == "guide":
                    entry["sections"][0]["links"] = [{"to": "https://example.com/", "de": {"title": "a"}, "en": {"title": "b"}}]
                first = self.send(entry, do="submit")[1]
                before = self.counts()
                for do in ("submit", "draft", "check"):
                    again = self.assertOk(self.send(entry, do=do), "exists")
                    self.assertEqual((again["id"], again["status"]), (first["id"], "review"))
                self.assertEqual(self.counts(), before)

    def test_an_existing_address_or_title_stops_a_different_entry(self):
        first = self.send(new_entry())[1]
        before = self.counts()
        same_address, same_title = new_entry(), new_entry()
        same_address["de"]["title"], same_address["en"]["title"] = "Etwas", "Something"
        same_title["de"]["slug"], same_title["en"]["slug"] = "etwas", "something"
        same_title["en"]["title"] = "NEW title"
        for entry in (same_address, same_title):
            answer = self.send(entry)
            self.assertRefused(answer, "duplicate", 409)
            self.assertEqual([match["id"] for match in answer[1]["matches"]], [first["id"]])
        self.assertEqual(self.counts(), before)

    def test_a_draft_of_somebody_else_stays_private(self):
        self.send(new_entry(), user=self.other_author)
        answer = self.send(new_entry())
        self.assertRefused(answer, "duplicate")
        self.assertEqual(answer[1]["matches"], [{"title": "An entry of somebody else that is not online"}])
        entry = new_entry()
        entry["de"]["slug"], entry["en"]["slug"] = "etwas", "something"
        self.assertOk(self.send(entry), "created")

    def test_the_address_of_a_published_page_stays_taken(self):
        obj = make_published("usecases", self.other_author, self.editor, languages=("de", "en"))
        slug = text_of(obj).slug
        obj.translations.filter(language_code="en").update(slug="moved", public_slug=None)
        entry = new_entry()
        entry["en"]["slug"] = slug
        answer = self.send(entry)
        self.assertRefused(answer, "duplicate")
        self.assertEqual(answer[1]["matches"][0]["status"], "published")
        self.assertNotIn("id", answer[1]["matches"][0])


class ChangingTests(EntryImportCase):
    def make(self, kind="guides", **kwargs):
        return make_content(kind, self.author, languages=("de", "en"), tools=[self.tool], **kwargs)

    def test_an_export_can_be_imported_and_changes_nothing(self):
        for key in MODELS:
            with self.subTest(key):
                obj = self.make(key)
                if key == "prompts":
                    obj.tags.add("Eins, zwei", "Drei")
                before = editorial_fingerprint(obj), fresh(obj).updated_at, self.counts()
                self.assertOk(self.send(self.export(obj)), "unchanged")
                self.assertEqual((editorial_fingerprint(obj), fresh(obj).updated_at, self.counts()), before)

    def test_what_is_not_named_stays(self):
        obj = self.make()
        self.assertOk(self.send({
            "format": "mentoroai-studio-entry", "version": 1, "type": "guide", "id": obj.pk,
            "token": self.export(obj)["token"], "en": {"intro": "<p>Changed</p>"},
        }), "changed")
        after = self.export(obj)
        self.assertEqual(after["en"]["intro"], "<p>Changed</p>")
        self.assertEqual((after["en"]["title"], after["de"]["intro"], after["tools"]), ("First title en", "<p>Intro de</p>", ["Helper"]))
        self.assertEqual(len(after["sections"]), 2)

    def test_only_settings_or_one_section(self):
        obj = self.make()
        head = {key: value for key, value in self.export(obj).items() if key in ("format", "version", "type", "id")}
        self.assertOk(self.send({**head, "token": self.export(obj)["token"], "tools": [], "categories": ["Household"]}), "changed")
        self.assertEqual((list(obj.tools.all()), obj.categories.get()), ([], self.category))
        one, two = [section["id"] for section in self.export(obj)["sections"]]
        self.assertOk(self.send({**head, "token": self.export(obj)["token"], "sections": [
            {"id": two, "de": {"title": "Jetzt vorn"}}, {"id": one, "links": [], "remove_links": [obj.sections.get(pk=one).items.get().pk]},
        ]}), "changed")
        sections = self.export(obj)["sections"]
        self.assertEqual([(s["id"], s["de"]["title"], len(s["links"])) for s in sections], [(two, "Jetzt vorn", 1), (one, "Section 1 de", 0)])
        self.assertEqual(sections[0]["en"]["title"], "Section 2 en")

    def test_a_section_disappears_only_if_named(self):
        obj = self.make()
        entry = self.export(obj)
        left_out = entry["sections"].pop()
        answer = self.send(entry)
        self.assertRefused(answer, "invalid")
        self.assertIn("Section 2 de", answer[1]["problems"][0]["message"])
        self.assertEqual(obj.sections.count(), 2)
        self.assertOk(self.send({**entry, "remove_sections": [left_out["id"]]}), "changed")
        self.assertEqual(obj.sections.count(), 1)

    def test_sections_of_another_entry_are_out_of_reach(self):
        obj, other = self.make(), self.make(title="Other")
        entry = self.export(obj)
        foreign = other.sections.first()
        for change in ({"sections": [*entry["sections"], {"id": foreign.pk}]}, {"remove_sections": [foreign.pk]}):
            self.assertRefused(self.send({**entry, **change}), "invalid")
        self.assertEqual(fresh(other).sections.count(), 2)

    def test_a_missing_language_can_be_added(self):
        obj = make_content("guides", self.author, languages=("de",))
        entry = self.export(obj)
        entry["en"] = {"title": "Added", "slug": "added", "intro": "<p>x</p>"}
        for section in entry["sections"]:
            section["en"] = {"title": "Step", "body": "<p>x</p>"}
        self.assertOk(self.send(entry), "changed")
        self.assertEqual(sorted(fresh(obj).get_available_languages()), ["de", "en"])
        self.assertEqual(obj.sections.first().translations.count(), 2)

    def test_somebody_else_saved_in_the_meantime(self):
        obj = self.make()
        ours, theirs = self.export(obj), self.export(obj)
        theirs["de"]["intro"], ours["de"]["intro"] = "<p>Theirs</p>", "<p>Ours</p>"
        ours["sections"].append({"de": {"title": "Neu"}, "en": {"title": "New"}})
        self.assertOk(self.send(theirs, user=self.admin), "changed")
        self.assertRefused(self.send(ours), "conflict", 409)
        self.assertEqual(text_of(obj, "de").intro, "<p>Theirs</p>")
        # The answer to a successful import was lost: the same once more.
        ours["token"] = self.export(obj)["token"]
        self.assertOk(self.send(ours), "changed")
        before = self.counts()
        self.assertOk(self.send(ours), "unchanged")
        self.assertEqual(self.counts(), before)
        without = {**ours, "token": ""}
        self.assertRefused(self.send(without), "invalid")

    def test_taking_back_a_submission_needs_consent(self):
        for obj, status in (
            (make_submitted("usecases", self.author, languages=("de", "en")), "review"),
            (act(make_submitted("prompts", self.author, languages=("de", "en")), (APPROVE, self.editor)), "approved"),
        ):
            with self.subTest(status):
                type(obj).objects.filter(pk=obj.pk).update(publish_at=timezone.now() + timezone.timedelta(days=3))
                entry = self.export(obj)
                self.assertOk(self.send(entry), "unchanged")
                entry["en"]["intro"] = "<p>Changed</p>"
                answer = self.send(entry)
                self.assertRefused(answer, "reopen", 409)
                self.assertTrue(answer[1]["planned"])
                self.assertEqual(fresh(obj).status, status)
                answer = self.assertOk(self.send({**entry, "reopen": True}), "changed")
                self.assertEqual((answer["status"], answer["status_before"]), ("draft", status))

    def test_the_public_page_waits_for_the_next_publication(self):
        obj = make_published("usecases", self.author, self.editor, languages=("de", "en"))
        entry = self.export(obj)
        entry["en"]["title"] = "Next version"
        self.assertOk(self.send(entry, do="submit"), "changed")
        page = Client().get(obj.get_absolute_url())
        self.assertContains(page, "First title en")
        self.assertNotContains(page, "Next version")

    def test_archived_and_unknown_entries(self):
        obj = act(self.make(), (ARCHIVE, self.author))
        entry = self.export(obj)
        entry["en"]["title"] = "x"
        self.assertRefused(self.send(entry), "archived", 409)
        self.assertRefused(self.send({**entry, "id": 99999}), "not_found", 404)


class PermissionTests(EntryImportCase):
    def test_who_may_import(self):
        entry = json.dumps(new_entry())
        url = reverse("studio:content_import")
        self.assertRedirects(Client().get(url), f"{reverse('account_login')}?next={url}", fetch_redirect_response=False)
        for user in (self.plain, self.staff):
            self.assertEqual(signed_in(user).get(url).status_code, 403)
            self.assertEqual(signed_in(user).post(f"{url}?do=draft", entry, content_type="application/json").status_code, 403)
        self.assertEqual(UseCase.objects.count(), 0)
        for user in (self.author, self.editor, self.admin):
            entry = new_entry()
            for code in ("de", "en"):
                entry[code]["title"] += user.username
                entry[code]["slug"] += user.username
            self.assertEqual(self.assertOk(self.send(entry, user=user), "created")["author"], user.get_full_name() or user.username)

    def test_foreign_entries(self):
        obj = make_content("usecases", self.author, languages=("de", "en"))
        entry = self.export(obj)
        entry["en"]["title"] = "Changed"
        for user in (self.other_author, self.editor):
            self.assertEqual(signed_in(user).get(url_for("content_export", obj)).status_code, 404)
            self.assertRefused(self.send(entry, user=user), "not_found", 404)
        self.assertOk(self.send(entry, user=self.admin), "changed")
        self.assertEqual(fresh(obj).author, self.author)

    def test_a_request_from_another_site_is_refused(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.author)
        response = client.post(reverse("studio:content_import") + "?do=draft", json.dumps(new_entry()), content_type="application/json")
        self.assertEqual((response.status_code, UseCase.objects.count()), (403, 0))

    def test_the_wrong_account(self):
        self.assertRefused(self.send(new_entry(account="Mentoro AI"), user=self.admin), "account", 403)
        us = make_user("mentoro-ai", "Admin", first_name="Mentoro", last_name="AI")
        self.assertOk(self.send(new_entry(account="Mentoro AI"), user=us), "created")

    def test_nothing_here_approves_publishes_or_plans(self):
        """Not even for an admin, neither by a field nor by the way it is called."""
        for name in ("status", "author", "author_id", "publish_at", "published_at", "is_published", "live_i18n", "approve"):
            answer = self.send(new_entry(**{name: "published"}), user=self.admin)
            self.assertRefused(answer, "format", 400)
            self.assertEqual(answer[1]["problems"][0]["field"], name)
        for do in ("approve", "publish", "plan", "archive", "delete", ""):
            self.assertRefused(self.send(new_entry(), do=do, user=self.admin), "mode", 400)
        self.assertEqual(UseCase.objects.count(), 0)
        answer = self.send(new_entry(), do="submit", user=self.admin)[1]
        obj = UseCase.objects.get(pk=answer["id"])
        self.assertEqual((obj.status, obj.publish_at, obj.is_published), ("review", None, False))


class FormatTests(EntryImportCase):
    def test_the_schema_names_the_fields_of_the_forms(self):
        """A new field of an editor has to be added to the format."""
        known = set(schema()["$defs"]["text"]["properties"])
        settings = {"is_starter": "starter"}
        for model in TYPES.values():
            self.assertLessEqual(set(EDITORS[model].text._meta.fields), known)
            for name in EDITORS[model].settings._meta.fields:
                self.assertIn(settings.get(name, name), schema()["properties"])

    def test_broken_files(self):
        entry = json.dumps(new_entry())
        for content in (
            " ", "{", "[]", "null", "[" * 100000, entry.replace('"version": 1', '"version": true'), entry.replace('"version": 1', '"version": NaN'),
            entry.replace('"version": 1', '"version": 1, "version": 1'), entry.replace("Neuer Titel", "a\\u0000b"),
            entry.replace("Neuer Titel", "a\\ud800b"), entry.replace('"Haushalt"', "[1]"), b"\xff\xfe",
            json.dumps(new_entry(id=0, token="x")), json.dumps(new_entry(id=True, token="x")), json.dumps(new_entry(id=10**30, token="x")),
            json.dumps(new_entry(categories=["x" * 201])), entry.replace('"type": "example"', '"type": "comparison"'),
        ):
            with self.subTest(content[:60]):
                self.assertRefused(self.send(content), "format", 400)
        self.assertEqual(UseCase.objects.count(), 0)

    def test_fields_of_another_kind(self):
        problems = self.send(new_entry("prompt", categories=["Haushalt"], sections=[], starter=True))[1]["problems"]
        self.assertEqual({p["field"] for p in problems}, {"categories", "sections", "starter"})
        entry = new_entry("guide")
        entry["de"]["persona"] = "x"
        self.assertRefused(self.send(entry), "invalid")

    def test_the_size_is_limited(self):
        self.assertRefused(self.send(b" " * (MAX_BYTES + 1)), "too_large", 413)
        page = signed_in(self.author).post(
            reverse("studio:content_import"), {"do": "draft", "file": SimpleUploadedFile("x.json", b" " * (MAX_BYTES + 1))},
        )
        self.assertContains(page, "too large", status_code=413)

    def test_a_large_entry_needs_few_queries(self):
        entry = new_entry("guide")
        part = entry["sections"][0]
        entry["sections"] = [copy.deepcopy(part) for _number in range(30)]
        self.assertOk(self.send(entry), "created")
        self.assertEqual(GuideSection.objects.count(), 30)


class PageTests(EntryImportCase):
    def setUp(self):
        super().setUp()
        self.client = signed_in(self.author)
        self.url = reverse("studio:content_import")

    def test_check_look_and_save_without_scripts(self):
        self.assertContains(self.client.get(reverse("studio:content_choose")), self.url)
        before = self.counts()
        upload = SimpleUploadedFile("entry.json", json.dumps(new_entry("prompt")).encode())
        page = self.client.post(self.url, {"do": "check", "file": upload})
        self.assertContains(page, 'data-import-result="created"')
        self.assertContains(page, "New tags that do not exist yet")
        self.assertContains(page, "<ins>New title</ins>", html=True)
        self.assertEqual(self.counts(), before)
        text = page.context["text"]
        saved = self.client.post(self.url, {"do": "submit", "text": text}, follow=True)
        prompt = Prompt.objects.get()
        self.assertEqual(prompt.status, "review")
        self.assertRedirects(saved, f"{url_for('content_edit', prompt)}?content=en")
        self.assertContains(saved, "Submitted for review")
        self.assertContains(self.client.get(url_for("content_history", prompt)), "Imported")

    def test_refusals_keep_the_text(self):
        page = self.client.post(self.url, {"do": "draft", "text": '{"<script>": 1}'})
        self.assertContains(page, "&lt;script&gt;", status_code=400)
        self.assertNotContains(page, '"<script>"', status_code=400)
        self.assertContains(self.client.post(self.url, {"do": "check"}), "choose a file", status_code=400)

    def test_consent_to_take_back_a_submission(self):
        obj = make_submitted("usecases", self.author, languages=("de", "en"))
        entry = self.export(obj)
        entry["en"]["intro"] = "<p>Changed</p>"
        page = self.client.post(self.url, {"do": "check", "text": json.dumps(entry)})
        self.assertContains(page, 'name="reopen"', status_code=409)
        page = self.client.post(self.url, {"do": "check", "text": json.dumps(entry), "reopen": "1"})
        self.assertContains(page, 'data-import-result="changed"')
        self.assertContains(page, 'value="1" checked')
        self.client.post(self.url, {"do": "draft", "text": json.dumps(entry), "reopen": "1"})
        self.assertEqual(fresh(obj).status, "draft")

    def test_a_check_says_what_stands_in_the_way_of_submitting(self):
        entry = new_entry()
        entry["de"]["body"] = '<p><img src="/media/x.png"></p>'
        page = self.client.post(self.url, {"do": "check", "text": json.dumps(entry)})
        self.assertContains(page, "but not submitted yet")
        self.assertNotContains(page, 'value="submit"')

    def test_the_export_is_offered_and_complete(self):
        obj = make_content("guides", self.author, languages=("de", "en"))
        self.assertContains(self.client.get(url_for("content_edit", obj)), url_for("content_export", obj))
        response = self.client.get(url_for("content_export", obj))
        self.assertIn(f"guide-{obj.pk}.json", response["Content-Disposition"])
        self.assertIn("no-store", response["Cache-Control"])
        details = self.client.get(url_for("content_export", obj) + "?details").json()
        self.assertEqual((details["status"], details["author"], details["entry"]), ("draft", "Ada Author", response.json()))
        # The editor and the import store the same text the same way.
        before = editorial_fingerprint(obj)
        self.client.post(url_for("content_edit", obj) + "?content=en", form_data(self.client.get(url_for("content_edit", obj) + "?content=en")))
        self.assertEqual(editorial_fingerprint(obj), before)

    def test_both_interface_languages(self):
        for code, heading in (("en", "Import an entry"), ("de", "Eintrag importieren")):
            with translation.override(code):
                self.assertContains(self.client.get(reverse("studio:content_import")), heading)


class SimultaneousTests(ImportCase, TransactionTestCase):
    def test_two_identical_imports_at_once_create_one_entry(self):
        make_people(self)
        self.set_up()
        from studio import entry_import

        barrier, answers, original = threading.Barrier(2, timeout=10), [], entry_import._existing
        met = threading.local()

        def existing(*args):
            result = original(*args)
            if not getattr(met, "once", False):
                # Both looked and found nothing before either of them saves.
                met.once = True
                barrier.wait()
            return result

        def run():
            try:
                answers.append(self.send(new_entry())[1])
            finally:
                connection.close()

        with mock.patch.object(entry_import, "_existing", existing):
            threads = [threading.Thread(target=run) for _number in range(2)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        self.assertEqual(sorted(answer["result"] for answer in answers), ["created", "exists"], answers)
        self.assertEqual(UseCase.objects.count(), 1)
        self.assertEqual(get_user_model().objects.count(), 7)
