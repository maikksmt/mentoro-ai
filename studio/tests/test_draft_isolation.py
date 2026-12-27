"""
The boundary between draft and public site, for every public surface at once.

The main test photographs all public pages, rewrites every part of the drafts,
and requires the pages to be the same byte for byte. Nobody has to think of the
one place that still reads a current row; the comparison finds it.
"""
import re
from io import StringIO
from unittest.mock import patch

from django.core.cache import cache
from django.core.management import call_command
from django.test import Client, TestCase
from django.utils import translation

from catalog.models import Category
from compare.models import ComparisonToolEntry
from core.editorial_content import editing
from core.editorial_revisions import history, payload_from_version
from core.editorial_workflow import Refusal, WorkflowRefused
from core.projections import public_content_url
from core.services import (
    get_public_inventory,
    related_comparisons,
    related_guides,
    related_prompts,
    related_usecases,
    resolve_public_starter_guide,
)
from guides.models import Guide, GuideItem, GuideSection
from studio.tests.helpers import (
    APPROVE,
    ARCHIVE,
    MODELS,
    PUBLISH,
    SUBMIT,
    act,
    add_text,
    fresh,
    make_content,
    make_people,
    make_published,
    make_tool,
    public_url,
    text_of,
)

RELATED = {"guides": related_guides, "prompts": related_prompts,
           "usecases": related_usecases, "comparisons": related_comparisons}
LISTS = {"guides": "guides", "prompts": "prompts", "usecases": "usecases", "comparisons": "compare"}


def photograph(urls) -> dict[str, tuple[int, str]]:
    """What a visitor without an account gets, without per-request tokens."""
    cache.clear()
    visitor, pages = Client(), {}
    for url in urls:
        response = visitor.get(url)
        text = response.content.decode()
        text = re.sub(r'(csrfmiddlewaretoken" value|nonce|csrf-token" content)="[^"]*"', "", text)
        pages[url] = (response.status_code, text)
    return pages


class DraftIsolationTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        make_people(cls)
        cls.shared, cls.other = make_tool("Sharedtool"), make_tool("Othertool")
        cls.category = Category.objects.create()
        cls.other_category = Category.objects.create()
        for number, category in enumerate((cls.category, cls.other_category)):
            for language in ("en", "de"):
                add_text(category, language, name=f"Category {number} {language}", slug=f"category-{number}-{language}")
        cls.shared.categories.add(cls.category)
        cls.other.categories.add(cls.other_category)

    def setUp(self):
        cache.clear()
        translation.activate("en")

    def publish(self, key, *, title, tool=None, tag=None, category=None, starter=False, languages=("en", "de")):
        obj = make_content(key, self.author, title=title, languages=languages, tools=[tool or self.other])
        if key == "guides":
            obj.categories.set([category] if category else [])
            Guide.objects.filter(pk=obj.pk).update(is_starter=starter)
        if key == "prompts" and tag:
            obj.tags.set([tag])
        return self.republish(obj)

    def republish(self, obj):
        return act(obj, (SUBMIT, self.author), (APPROVE, self.editor), (PUBLISH, self.author))

    def rewrite_draft(self, obj, *, starter=False):
        """Change everything an author can change, and drop German."""
        with editing(obj, actor=self.author, comment="test", expected_token=None) as session:
            draft = session.obj
            row = text_of(draft)
            row.title, row.slug = "Draftword title", f"draftword-{draft.pk}-{draft._meta.model_name}"
            row.intro = row.body = "<p>Draftword text</p>"
            if hasattr(row, "persona"):
                row.persona = "Draftword persona"
            row.save()
            text_of(draft, "de").delete()
            draft._translations_cache.clear()
            if hasattr(draft, "tool_entries"):
                draft.tool_entries.all().delete()
                entry = ComparisonToolEntry.objects.create(comparison=draft, tool=self.other, position=0)
                add_text(entry, "en", label="Draftword label", summary="")
            else:
                draft.tools.set([self.other])
            if hasattr(draft, "categories"):
                draft.categories.set([self.other_category])
                draft.is_starter = starter
                draft.sections.first().delete()
                section = GuideSection.objects.create(guide=draft, order=9)
                add_text(section, "en", title="Draftword section", body="")
                item = GuideItem.objects.create(section=section, kind="external", url="https://example.com/draftword", order=0)
                add_text(item, "en", title="Draftword link", teaser="")
            if hasattr(draft, "tags"):
                draft.tags.set(["draftword"])
            draft.save()
        return fresh(obj)


class EveryPublicPageTests(DraftIsolationTestCase):
    def test_no_draft_change_is_public_before_the_next_publication(self):
        objects = []
        for key in MODELS:
            for number in range(3):
                objects.append(self.publish(
                    key, title=f"Livetitle {number}", tool=(self.shared, self.shared, self.other)[number],
                    tag="Livetag" if number < 2 else None, category=self.category if number < 2 else None,
                    starter=key == "guides" and number == 0,
                ))
        old_addresses = [public_url(obj, language) for obj in objects for language in ("en", "de")]
        surfaces = []
        for prefix in ("en", "de"):
            surfaces += [f"/{prefix}/", f"/{prefix}/sitemap.xml"]
            surfaces += [f"/{prefix}/{path}/" for path in (*LISTS.values(), "catalog")]
            surfaces += [f"/{prefix}/search/?q={word}" for word in ("Livetitle", "Draftword", "Sharedtool")]
            surfaces += [f"/{prefix}/compare/?q={word}" for word in ("Livetitle", "Draftword", "Sharedtool", "Othertool")]
            surfaces += [f"/{prefix}/compare/?category=category-{number}-{prefix}" for number in (0, 1)]
        surfaces += [self.shared.get_absolute_url(), self.other.get_absolute_url()]

        before = photograph(old_addresses + surfaces)
        self.assertEqual({status for status, _text in before.values()}, {200})
        self.assertIn("Livetitle 0 en", before["/en/"][1])

        drafts = [self.rewrite_draft(obj, starter=obj is objects[1]) for obj in objects]
        for step in ((), (SUBMIT, self.author), (APPROVE, self.editor)):
            if step:
                drafts = [act(obj, step) for obj in drafts]
            after = photograph(old_addresses + surfaces)
            for url, page in before.items():
                with self.subTest(url=url, after=step[:1]):
                    self.assertTrue(after[url] == page, "the public page changed with the draft")
        for obj in drafts:
            slug = text_of(obj).slug
            url = public_url(obj).rsplit("/", 2)[0] + f"/{slug}/"
            self.assertEqual(self.client.get(url).status_code, 404, url)

        # Now it is published, and all of it counts.
        published = [act(obj, (PUBLISH, self.author)) for obj in drafts]
        for obj in published:
            with self.subTest(published=obj._meta.label, pk=obj.pk):
                page = self.client.get(public_url(obj))
                self.assertContains(page, "Draftword title")
                self.assertNotContains(page, "Livetitle 1")
        after = photograph(old_addresses[2:4] + ["/en/compare/?q=Draftword", "/en/sitemap.xml", "/de/sitemap.xml"])
        self.assertEqual([after[url][0] for url in old_addresses[2:4]], [404, 404])
        self.assertIn("Draftword title", after["/en/compare/?q=Draftword"][1])
        self.assertIn("draftword-", after["/en/sitemap.xml"][1])
        self.assertNotIn(old_addresses[3], after["/de/sitemap.xml"][1])


class RelatedContentTests(DraftIsolationTestCase):
    def ranking(self, key, obj):
        return [found.pk for found in RELATED[key](fresh(obj), language_code="en")]

    def test_neither_side_can_change_a_recommendation_with_a_draft(self):
        for key in MODELS:
            with self.subTest(type=key):
                wanted = {"tool": self.shared, "tag": "Shared", "category": self.category}
                source = self.publish(key, title="Source", **wanted)
                match = self.publish(key, title="Match", **wanted)
                newer = self.publish(key, title="Newer")
                if key == "usecases":
                    # Same persona everywhere, so the tools decide.
                    self.assertEqual(source.live_i18n["en"]["persona"], newer.live_i18n["en"]["persona"])
                self.assertEqual(self.ranking(key, source), [match.pk, newer.pk])
                self.rewrite_draft(match)
                self.assertEqual(self.ranking(key, source), [match.pk, newer.pk], "candidate side")
                self.rewrite_draft(source)
                self.assertEqual(self.ranking(key, source), [match.pk, newer.pk], "source side")
                self.republish(source)
                self.assertEqual(self.ranking(key, source), [newer.pk, match.pk], "after publication")

    def test_content_published_before_the_snapshot_keeps_its_relations(self):
        """No ``live_structure`` yet: the current rows still are the published ones."""
        for key in ("guides", "prompts", "usecases"):
            with self.subTest(type=key):
                wanted = {"tool": self.shared, "tag": "Shared", "category": self.category}
                source, match, newer = (
                    self.publish(key, title="Source", **wanted), self.publish(key, title="Match", **wanted),
                    self.publish(key, title="Newer"),
                )
                MODELS[key].objects.update(live_structure=None)
                self.assertEqual(self.ranking(key, source), [match.pk, newer.pk])


class StarterGuideTests(DraftIsolationTestCase):
    def starter(self, language="en"):
        return resolve_public_starter_guide(language)

    def test_stays_on_the_homepage_through_a_whole_editing_cycle(self):
        guide = self.publish("guides", title="Start here", starter=True)
        german = self.starter("de")
        expected = {"title": "Start here en", "url": public_url(guide)}
        self.assertEqual(self.starter(), expected)
        self.rewrite_draft(guide)
        for step in ((), (SUBMIT, self.author), ("request_rework", self.editor, "x"), (SUBMIT, self.author), (APPROVE, self.editor)):
            if step:
                act(guide, step)
            with self.subTest(after=step[:1]):
                cache.clear()
                self.assertEqual(self.starter(), expected)
                self.assertEqual(self.starter("de"), german)
                self.assertContains(self.client.get("/en/"), expected["url"])
                self.assertContains(self.client.get("/en/guides/"), "Start here en")
        # The new version is no starter any more, and now that counts.
        act(guide, (PUBLISH, self.author))
        self.assertIsNone(self.starter())

    def test_new_choice_counts_with_its_publication(self):
        guide = self.publish("guides", title="Not yet")
        Guide.objects.filter(pk=guide.pk).update(is_starter=True)
        self.assertIsNone(self.starter())
        self.republish(guide)
        self.assertEqual(self.starter()["url"], public_url(guide))

    def test_a_second_starter_waits_until_the_first_is_republished_without_it(self):
        first = self.publish("guides", title="First", starter=True)
        # Switched off in the draft only: visitors still get the first one.
        Guide.objects.filter(pk=first.pk).update(is_starter=False)
        second = self.publish("guides", title="Second")
        act(second, (ARCHIVE, self.author), ("restore_to_draft", self.author))
        Guide.objects.filter(pk=second.pk).update(is_starter=True)
        with self.assertRaises(WorkflowRefused) as caught:
            self.republish(second)
        self.assertEqual(caught.exception.reason, Refusal.STARTER_CONFLICT)
        self.republish(first)
        act(second, (PUBLISH, self.author))
        self.assertEqual(self.starter()["title"], "Second en")

    def test_archived_starter_disappears(self):
        guide = self.publish("guides", title="Start here", starter=True)
        act(guide, (ARCHIVE, self.author))
        self.assertIsNone(self.starter())


class AddressAndLanguageTests(DraftIsolationTestCase):
    def test_language_missing_in_the_draft_stays_online_and_linked(self):
        for key in MODELS:
            obj = self.publish(key, title="Both")
            german = public_url(obj, "de")
            self.rewrite_draft(obj)
            with self.subTest(type=key):
                self.assertEqual(self.client.get(german).status_code, 200)
                self.assertContains(self.client.get(public_url(obj)), german)

    def test_language_added_to_the_draft_is_not_advertised(self):
        for key in MODELS:
            obj = self.publish(key, title="English only", languages=("en",))
            add_text(obj, "de", title="Entwurf", slug=f"entwurf-{obj.pk}-{key}", intro="", body="<p>x</p>",
                     **({"persona": "P"} if key == "usecases" else {}))
            with self.subTest(type=key):
                self.assertNotContains(self.client.get(public_url(obj)), f"entwurf-{obj.pk}")
                self.assertEqual(public_content_url(fresh(obj), language_code="de"), "#")
                self.assertNotIn(f"entwurf-{obj.pk}", self.client.get("/de/sitemap.xml").content.decode())

    def test_published_address_of_another_page_cannot_be_taken(self):
        for key in MODELS:
            first = self.publish(key, title="First")
            slug = text_of(first).slug
            self.rewrite_draft(first)  # frees the slug in the translation table
            second = make_content(key, self.author, title="Second")
            row = text_of(second)
            row.slug = slug
            row.save()
            with self.subTest(type=key), self.assertRaises(WorkflowRefused) as caught:
                self.republish(second)
            self.assertEqual(caught.exception.reason, Refusal.SLUG_CONFLICT)

    def test_links_follow_the_public_state_of_their_target(self):
        target = self.publish("prompts", title="Target")
        guide = make_content("guides", self.author, languages=("en",))
        item = guide.sections.first().items.first()
        item.url, item.content_object = "", target
        item.save()
        guide = self.republish(guide)
        published_address = public_url(target)
        self.rewrite_draft(target)
        self.assertContains(self.client.get(public_url(guide)), published_address)
        act(target, (ARCHIVE, self.author))
        page = self.client.get(public_url(guide))
        self.assertNotContains(page, published_address)
        self.assertNotContains(page, "Link 1 en")
        target.delete()
        self.assertEqual(self.client.get(public_url(guide)).status_code, 200)


class InventoryCacheTests(DraftIsolationTestCase):
    def test_publishing_and_archiving_refresh_the_cached_figures(self):
        with patch("core.services.PUBLIC_INVENTORY_CACHE_TIMEOUT", 3600):
            self.assertEqual(get_public_inventory("en")["counts"]["guides"], 0)
            with self.captureOnCommitCallbacks(execute=True):
                guide = make_published("guides", self.author, self.editor)
            self.assertEqual(get_public_inventory("en")["counts"]["guides"], 1)
            with self.captureOnCommitCallbacks(execute=True):
                act(guide, (ARCHIVE, self.author))
            self.assertEqual(get_public_inventory("en")["counts"]["guides"], 0)


class RollbackTests(DraftIsolationTestCase):
    """The release before the Studio reads structure from the current rows, as
    content without ``live_structure`` still does here."""

    def test_prepared_data_shows_no_draft_without_the_snapshot(self):
        objects = [self.publish(key, title="Live", tool=self.shared, tag="Live") for key in MODELS]
        untouched = self.publish("guides", title="Untouched")
        urls = [public_url(obj, language) for obj in (*objects, untouched) for language in ("en", "de")]
        before = photograph(urls)
        for number, obj in enumerate(objects):
            self.rewrite_draft(obj)
            if number % 2:
                act(obj, (SUBMIT, self.author), (APPROVE, self.editor))
        titles = [text_of(obj).title for obj in objects]
        output = StringIO()
        call_command("prepare_rollback", stdout=output)
        self.assertIn("4 to reset", output.getvalue())
        self.assertEqual([text_of(obj).title for obj in objects], titles)

        call_command("prepare_rollback", "--apply", stdout=output)
        self.assertIn("4 reset", output.getvalue())
        for obj in objects:
            obj = fresh(obj)
            with self.subTest(type=obj._meta.label):
                self.assertIsNone(obj.live_structure)
                self.assertEqual((text_of(obj).title, obj.status, obj.author), ("Live en", "draft", self.author))
                kept = payload_from_version(history(obj)[1])
                self.assertEqual(kept["translations"][0]["title"], "Draftword title")
        self.assertEqual(fresh(untouched).status, "published")
        after = photograph(urls)
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(*(re.sub(r"\d{4}-\d\d-\d\dT[\d:.+]+", "", page[url][1]) for page in (before, after)))
