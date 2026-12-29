"""Narrowing the results by category and tag (#255)."""
from dataclasses import replace
from unittest import skipUnless

from django.db import connection
from django.test import SimpleTestCase, TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from catalog.models import Category, Tool
from core.editorial_actions import EditorialAction
from core.editorial_workflow import perform, workflow_token
from glossary.models import GlossaryTerm
from search.facets import narrow
from search.result_types import SearchFacet, SearchResultKind, SearchTopic
from search.tests.editorial_fixtures import ADAPTER_SPECS, make_author
from search.tests.search_page_fixtures import make_response, make_result

SPECS = {spec.name: spec for spec in ADAPTER_SPECS}
MARKETING = SearchTopic(SearchFacet.CATEGORY, "marketing", "Marketing")
WRITING = SearchTopic(SearchFacet.CATEGORY, "writing", "Writing")
EMAIL = SearchTopic(SearchFacet.TAG, "e-mail", "E-Mail")


def result(kind, number, *topics):
    return replace(make_result(kind, number), topics=topics)


class NarrowTests(SimpleTestCase):
    def setUp(self):
        self.response = make_response(value="ai", results=(
            result(SearchResultKind.TOOL, 1, MARKETING, WRITING),
            result(SearchResultKind.GUIDE, 2, MARKETING),
            result(SearchResultKind.PROMPT, 3, EMAIL),
            result(SearchResultKind.PROMPT, 4),
        ))

    def ids(self, **values):
        return [found.object_id for found in narrow(self.response, **values).results]

    def test_type_and_topic_combine(self):
        self.assertEqual(self.ids(), [1, 2, 3, 4])
        self.assertEqual(self.ids(topic="category-marketing"), [1, 2])
        self.assertEqual(self.ids(topic="category-marketing", kind="guide"), [2])
        self.assertEqual(self.ids(topic="tag-e-mail"), [3])

    def test_every_number_says_what_a_choice_will_show(self):
        narrowed = narrow(self.response, kind="tool", topic="category-marketing")
        self.assertEqual([(kind, count) for kind, count, _url in narrowed.kind_links],
                         [(SearchResultKind.TOOL, 1), (SearchResultKind.GUIDE, 1)])
        self.assertEqual(narrowed.total_count, 2)
        for option in (*narrow(self.response).categories, *narrow(self.response).tags):
            with self.subTest(topic=option.topic.value):
                self.assertEqual(len(self.ids(topic=option.topic.value)), option.count)

    def test_only_topics_of_the_chosen_type_are_offered(self):
        narrowed = narrow(self.response, kind="prompt")
        self.assertEqual(narrowed.categories, ())
        self.assertEqual([option.topic for option in narrowed.tags], [EMAIL])

    def test_a_filter_without_results_is_left_out_and_reported(self):
        narrowed = narrow(self.response, kind="prompt", topic="tag-unknown")
        self.assertEqual([found.object_id for found in narrowed.results], [3, 4])
        self.assertTrue(narrowed.topic_is_unknown)
        self.assertIsNone(narrowed.topic)

    def test_topics_that_change_nothing_are_not_offered(self):
        response = make_response(results=(result(SearchResultKind.TOOL, 1, MARKETING),))
        self.assertEqual(narrow(response).categories, ())

    def test_addresses_keep_the_other_choice(self):
        narrowed = narrow(self.response, kind="tool", topic="category-marketing")
        self.assertEqual(narrowed.url_without_kind, "?q=ai&topic=category-marketing")
        self.assertEqual(narrowed.url_without_filters, "?q=ai")

    def test_two_spellings_are_one_tag(self):
        other = SearchTopic(SearchFacet.TAG, "e-mail", "e-mail")
        response = make_response(results=(
            result(SearchResultKind.PROMPT, 1, EMAIL), result(SearchResultKind.PROMPT, 2, other),
            result(SearchResultKind.PROMPT, 3),
        ))
        self.assertEqual([option.count for option in narrow(response).tags], [2])


@skipUnless(connection.vendor == "postgresql", "PostgreSQL full-text search required")
class PublishedTopicTests(TestCase):
    """The filter against real content, published through the workflow."""

    @classmethod
    def setUpTestData(cls):
        cls.author = make_author("facet-editor")
        cls.author.is_superuser = True
        cls.author.save()
        cls.marketing = cls.category("Marketing DE", "marketing-de", "Marketing EN", "marketing-en")
        cls.secret = cls.category("Geheimplan", "geheimplan", "Secret plan", "secret-plan")
        cls.tool = Tool.objects.create(slug="facet-tool", published_at=timezone.now())
        for language in ("de", "en"):
            cls.tool.create_translation(language, name="Facettoken tool")
        cls.tool.categories.add(cls.marketing)
        cls.guide = cls.publish("guide", lambda obj: obj.categories.add(cls.marketing))
        cls.usecase = cls.publish("usecase", lambda obj: obj.categories.add(cls.marketing))
        cls.prompt = cls.publish("prompt", lambda obj: obj.tags.add("E-Mail & Post"))

    @staticmethod
    def category(german, german_slug, english, english_slug):
        category = Category.objects.create()
        category.create_translation("de", name=german, slug=german_slug)
        category.create_translation("en", name=english, slug=english_slug)
        return category

    @classmethod
    def publish(cls, name, relate):
        obj = SPECS[name].model.objects.create(author=cls.author)
        for language in ("de", "en"):
            obj.create_translation(language, title="Facettoken heading", slug=f"facet-{name}-{language}")
        relate(obj)
        for action in (EditorialAction.SUBMIT_FOR_REVIEW, EditorialAction.APPROVE, EditorialAction.PUBLISH):
            obj = perform(obj, action, actor=cls.author, token=workflow_token(obj))
        return obj

    def page(self, language="en", **values):
        response = self.client.get(f"/{language}/search/", {"q": "Facettoken", **values})
        self.assertEqual(response.status_code, 200)
        return response

    def kinds(self, response):
        return sorted(str(found.kind) for found in response.context["shown_results"])

    def test_a_category_finds_all_three_kinds_that_use_it_in_both_languages(self):
        for language in ("de", "en"):
            with self.subTest(language=language):
                page = self.page(language, topic=f"category-marketing-{language}")
                self.assertEqual(self.kinds(page), ["guide", "tool", "usecase"])
                self.assertContains(page, f"Marketing {language.upper()} (3)")

    def test_a_tag_finds_prompts(self):
        page = self.page(topic="tag-e-mail & post")
        self.assertEqual(self.kinds(page), ["prompt"])
        self.assertContains(page, "E-Mail &amp; Post (1)")

    def test_the_choice_survives_a_change_of_language(self):
        page = self.page("en", topic="category-marketing-de")
        self.assertEqual(self.kinds(page), ["guide", "tool", "usecase"])

    def test_assignments_of_a_draft_stay_unknown(self):
        for obj in (self.guide, self.usecase):
            obj.categories.set([self.secret])
        self.prompt.tags.set(["Geheimtag"], clear=True)
        page = self.page()
        self.assertNotContains(page, "Secret plan")
        self.assertNotContains(page, "Geheimtag")
        self.assertContains(page, "Marketing EN (3)")
        self.assertEqual(self.kinds(self.page(topic="category-secret-plan")), ["guide", "prompt", "tool", "usecase"])

    def test_a_category_of_withdrawn_content_is_not_offered(self):
        guide = self.guide
        guide.categories.set([self.secret])
        guide.archive(by=self.author)
        guide.save()
        self.assertNotContains(self.page(), "Secret plan")
        self.assertEqual(self.kinds(self.page(topic="category-marketing-en")), ["tool", "usecase"])

    def test_filtered_pages_stay_out_of_the_index(self):
        page = self.page(topic="category-marketing-en", type="tool")
        self.assertContains(page, '<meta name="robots" content="noindex,follow">')
        self.assertContains(page, "/en/search/\">")

    def test_hostile_values_are_harmless(self):
        for value in ("category-", "category-\x00", "tag-<script>", "x", "category-' OR 1=1"):
            with self.subTest(value=value):
                page = self.page(topic=value)
                self.assertEqual(len(page.context["shown_results"]), 4)
                self.assertNotContains(page, "tag-<script>")

    def test_topics_cost_no_query_of_their_own(self):
        def queries(**values):
            self.page(**values)  # fills the cached figures of the footer
            with CaptureQueriesContext(connection) as captured:
                self.page(**values)
            return len(captured)

        self.assertEqual(queries(), queries(topic="category-marketing-en"))

    def test_terms_lead_to_their_topic_and_step_back_behind_a_category(self):
        GlossaryTerm.objects.create(term="Facettoken", slug="facettoken", language="en",
                                    short_definition="A term.", category="Models & architectures")
        self.assertContains(self.page(), "/en/glossary/?q=Facettoken&amp;category=models-architectures")
        self.assertNotContains(self.page(topic="category-marketing-en"), "Explained in the glossary")
