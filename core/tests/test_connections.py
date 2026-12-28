"""
What the pages suggest: the rules of ``core.connections``, for guides, use
cases and prompts alike. Everything is published through the real workflow, so
the snapshots are the ones the website works with.
"""
from datetime import timedelta

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone, translation

from catalog.models import Category, Tool
from core.connections import EVERYDAY_MINIMUM, HUB_MINIMUM, KINDS
from core.editorial_content import editing
from core.services import page_suggestions, pages_in_category, pages_with_tool
from glossary.models import GlossaryTerm
from glossary.related import pages_about
from guides.models import GuideItem
from studio.tests.helpers import (
    APPROVE,
    ARCHIVE,
    PUBLISH,
    SUBMIT,
    act,
    add_text,
    fresh,
    make_content,
    make_people,
    make_tool,
    public_url,
    text_of,
)

KEYS = ("guides", "usecases", "prompts")


class ConnectionsTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        make_people(cls)

    def setUp(self):
        translation.activate("en")

    def publish(self, key, title, *, links=(), tools=(), languages=("en",), prepare=None):
        """A published page whose text links to pages, tools and terms."""
        obj = make_content(key, self.author, title=title, languages=languages, tools=tools)
        for language in languages:
            row = text_of(obj, language)
            row.body = "".join(
                f'<p><a href="{link if isinstance(link, str) else public_url(link, language)}">x</a></p>' for link in links
            ) or "<p>Text</p>"
            row.save()
        if prepare:
            prepare(obj)
        return act(obj, (SUBMIT, self.author), (APPROVE, self.editor), (PUBLISH, self.author))

    def similar(self, obj, language="en"):
        return [item["title"] for item in page_suggestions(fresh(obj), language)["similar"]]

    def connected(self, obj, language="en"):
        return [item["title"] for item in page_suggestions(fresh(obj), language)["connected"]]


class SimilarPagesTests(ConnectionsTestCase):
    def test_nothing_in_common_means_no_suggestion(self):
        for key in KEYS:
            with self.subTest(type=key):
                page = self.publish(key, "One")
                self.publish(key, "Two")
                self.assertEqual(self.similar(page), [])

    def test_a_link_counts_in_both_directions(self):
        for key in KEYS:
            with self.subTest(type=key):
                target = self.publish(key, "Target")
                source = self.publish(key, "Source", links=[target])
                self.assertEqual(self.similar(source), ["Target en"])
                self.assertEqual(self.similar(target), ["Source en"])

    def test_the_closest_first_never_itself_and_at_most_three(self):
        tools = [make_tool() for _ in range(4)]
        page = self.publish("prompts", "Page", tools=tools)
        for number in range(1, 5):
            self.publish("prompts", f"Shares {number}", tools=tools[:number][-1:] if number == 1 else tools[4 - number:])
        self.assertEqual(self.similar(page)[0], "Shares 4 en")
        self.assertEqual(len(self.similar(page)), 3)
        self.assertNotIn("Page en", self.similar(page))

    def test_shared_category_or_tag_is_enough(self):
        category = Category.objects.create()
        one = self.publish("guides", "One", prepare=lambda obj: obj.categories.set([category]))
        self.publish("guides", "Two", prepare=lambda obj: obj.categories.set([category]))
        self.assertEqual(self.similar(one), ["Two en"])
        one = self.publish("prompts", "One", prepare=lambda obj: obj.tags.set(["Email"]))
        self.publish("prompts", "Two", prepare=lambda obj: obj.tags.set(["Email"]))
        self.assertEqual(self.similar(one), ["Two en"])

    def test_one_shared_mention_is_chance_and_two_are_a_subject(self):
        one = self.publish("guides", "One", links=["/en/glossary/token/", "/en/glossary/model/"])
        self.publish("guides", "Chance", links=["/en/glossary/token/"])
        self.publish("guides", "Subject", links=["/en/glossary/token/", "/en/glossary/model/"])
        self.assertEqual(self.similar(one), ["Subject en"])

    def test_what_most_pages_use_connects_nothing(self):
        everywhere = make_tool("Assistant")
        pages = [self.publish("usecases", f"Case {number}", tools=[everywhere]) for number in range(EVERYDAY_MINIMUM + 1)]
        self.assertEqual(self.similar(pages[0]), [])

    def test_the_persona_is_no_reason(self):
        page = self.publish("usecases", "One")
        other = self.publish("usecases", "Two")
        self.assertEqual(page.live_i18n["en"]["persona"], other.live_i18n["en"]["persona"])
        self.assertEqual(self.similar(page), [])

    def test_a_directory_of_pages_suggests_itself_nowhere(self):
        pages = [self.publish("guides", f"Page {number}") for number in range(HUB_MINIMUM + 1)]
        directory = self.publish("guides", "Directory", links=pages)
        self.assertEqual(self.similar(pages[0]), [])
        self.assertEqual(self.similar(directory), [])


class OtherKindsTests(ConnectionsTestCase):
    def test_linked_pages_find_each_other_across_kinds(self):
        prompt = self.publish("prompts", "Prompt")
        case = self.publish("usecases", "Case", links=[prompt])
        guide = self.publish("guides", "Guide", links=[case])
        self.assertEqual(self.connected(prompt), ["Case en"])
        self.assertEqual(self.connected(case), ["Guide en", "Prompt en"])
        self.assertEqual(self.connected(guide), ["Case en"])
        for page in (prompt, case, guide):
            for item in page_suggestions(page, "en")["connected"]:
                self.assertEqual(self.client.get(item["url"]).status_code, 200)
            self.assertContains(self.client.get(public_url(page)), "Goes well with this")

    def test_a_shared_tool_alone_connects_no_other_kinds(self):
        tool = make_tool()
        case = self.publish("usecases", "Case", tools=[tool])
        self.publish("prompts", "Prompt", tools=[tool])
        self.assertEqual(self.connected(case), [])
        self.assertNotContains(self.client.get(public_url(case)), "Goes well with this")

    def test_cards_of_a_guide_are_not_repeated_but_lead_back(self):
        case = self.publish("usecases", "Case")

        def add_card(guide):
            item = GuideItem(section=guide.sections.first(), kind="usecase", content_object=case, order=5)
            item.save()
            add_text(item, "en", title="Card", teaser="")

        guide = self.publish("guides", "Guide", prepare=add_card)
        self.assertEqual(self.connected(guide), [])
        self.assertEqual(self.connected(case), ["Guide en"])


class VisibilityTests(ConnectionsTestCase):
    def test_only_published_pages_of_the_language(self):
        both = self.publish("usecases", "Both", languages=("en", "de"))
        english = self.publish("guides", "English", links=[public_url(both)])
        draft = make_content("guides", self.author, title="Draft")
        row = text_of(draft)
        row.body = f'<a href="{public_url(both)}">x</a>'
        row.save()
        self.assertEqual(self.connected(both), ["English en"])
        self.assertEqual(self.connected(both, "de"), [])
        act(english, (ARCHIVE, self.admin))
        self.assertEqual(self.connected(both), [])

    def test_a_draft_changes_nothing_on_either_side(self):
        for key in KEYS:
            with self.subTest(type=key):
                target = self.publish(key, "Target")
                source = self.publish(key, "Source", links=[target])
                for page in (source, target):
                    with editing(page, actor=self.author, comment="test", expected_token=None) as session:
                        row = text_of(session.obj)
                        row.body, row.title, row.slug = "<p>No link</p>", "Draftword", f"draftword-{key}-{page.pk}"
                        row.save()
                    self.assertEqual(self.similar(source), ["Target en"])
                    self.assertEqual(self.similar(target), ["Source en"])
                act(source, (SUBMIT, self.author), (APPROVE, self.editor), (PUBLISH, self.author))
                self.assertEqual(self.similar(target), [])

    def test_the_address_in_the_other_language_is_no_link_in_this_one(self):
        target = self.publish("usecases", "Target", languages=("en", "de"))
        guide = self.publish("guides", "Guide", links=[public_url(target, "de")])
        self.assertEqual(self.connected(guide), [])

    @staticmethod
    def queries_of(page) -> int:
        with CaptureQueriesContext(connection) as queries:
            page_suggestions(page, "en")
        return len(queries)

    def test_the_number_of_queries_does_not_grow_with_the_pages(self):
        first = self.publish("prompts", "First")
        before = self.queries_of(first)
        for number in range(4):
            self.publish("prompts", f"More {number}", links=[first])
        after = self.queries_of(first)
        self.assertLessEqual(after, before + 1, "one more to fetch what was found, however much it is")


class PagesOfAToolTests(ConnectionsTestCase):
    def titles(self, tool, language="en"):
        return [item["title"] for item in pages_with_tool(tool, language_code=language)]

    def test_assigned_first_then_linked_and_nothing_else(self):
        tool, other = make_tool("Wanted"), make_tool("Other")
        self.publish("guides", "Linked", links=[tool])
        self.publish("guides", "Assigned with others", tools=[tool, other])
        self.publish("guides", "Assigned", tools=[tool])
        self.publish("guides", "Unrelated", tools=[other])
        self.publish("usecases", "Case", links=[tool])
        self.assertEqual(self.titles(tool), ["Assigned en", "Assigned with others en", "Linked en", "Case en"])
        page = self.client.get(tool.get_absolute_url("en"))
        self.assertContains(page, "Linked en")
        self.assertNotContains(page, "Unrelated en")

    def test_a_hidden_tool_connects_nothing(self):
        tool = make_tool()
        one = self.publish("guides", "One", links=[tool, "/en/glossary/token/"])
        self.publish("guides", "Two", links=[tool, "/en/glossary/token/"])
        self.assertEqual(self.similar(one), ["Two en"])
        Tool.objects.filter(pk=tool.pk).update(published_at=timezone.now() + timedelta(days=3))
        self.assertEqual(self.similar(one), [])


class PagesOfACategoryTests(ConnectionsTestCase):
    def test_a_category_page_shows_its_guides_and_a_guide_its_category(self):
        category = Category.objects.create()
        for language, name in (("en", "Images"), ("de", "Bilder")):
            add_text(category, language, name=name, slug=name.lower())
        tool = make_tool("Painter")
        guide = self.publish("guides", "Guide", tools=[tool], prepare=lambda obj: obj.categories.set([category]))
        self.assertNotContains(self.client.get(public_url(guide)), "All tools: Images")

        tool.categories.add(category)
        self.assertEqual([item["title"] for item in pages_in_category(category)], ["Guide en"])
        self.assertContains(self.client.get("/en/catalog/?category=images"), "Guide en")
        self.assertNotContains(self.client.get("/en/catalog/"), "Guide en")
        page = self.client.get(public_url(guide))
        self.assertContains(page, "All tools: Images")
        self.assertContains(page, tool.get_absolute_url("en"))


class PagesAboutATermTests(ConnectionsTestCase):
    def test_title_first_then_pages_that_lead_to_the_explanation(self):
        term = GlossaryTerm.objects.create(term="Embedding", slug="embedding", language="en", short_definition="x")
        self.publish("guides", "Search by meaning", links=["/en/glossary/embedding/"])
        self.publish("prompts", "Explain embeddings to me")
        self.publish("guides", "Something else", links=["/en/glossary/token/"])
        self.assertEqual(
            [page["title"] for page in pages_about(term)], ["Explain embeddings to me en", "Search by meaning en"]
        )


class KindsTests(TestCase):
    def test_every_editorial_kind_is_known(self):
        self.assertEqual({model._meta.app_label for model in KINDS}, {"guides", "usecases", "prompts"})
