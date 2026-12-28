"""Categories of practical examples and guides: the filter above the list, and
that an assignment follows the editorial workflow."""
from importlib import import_module

from django.apps import apps
from django.test import TestCase
from django.utils import translation

from catalog.models import Category
from core.editorial_content import editing
from studio.tests.helpers import (
    APPROVE,
    PUBLISH,
    SUBMIT,
    act,
    fresh,
    make_content,
    make_people,
    make_tool,
    public_url,
    signed_in,
)
from usecases.models import UseCase


class TopicsTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        make_people(cls)

    def setUp(self):
        translation.activate("en")
        self.garden, self.code = self.category("Everyday", "Alltag"), self.category("Coding", "Programmieren")

    def category(self, english, german):
        category = Category.objects.create()
        category.create_translation("en", name=english, slug=english.lower())
        category.create_translation("de", name=german, slug=german.lower())
        return category

    def publish(self, key, title, *categories):
        obj = make_content(key, self.author, title=title, languages=("en", "de"))
        obj.categories.set(categories)
        return act(obj, (SUBMIT, self.author), (APPROVE, self.editor), (PUBLISH, self.author))

    def titles(self, address):
        page = self.client.get(address)
        self.assertEqual(page.status_code, 200)
        return {obj.display_title for obj in page.context["object_list"]}


class TopicFilterTests(TopicsTestCase):
    def test_a_topic_shows_its_pages_and_the_choice_survives_the_language(self):
        for key in ("usecases", "guides"):
            with self.subTest(key):
                self.publish(key, "Plants", self.garden)
                self.publish(key, "Bugs", self.code)
                page = self.client.get(f"/en/{key}/")
                self.assertEqual([topic.name for topic in page.context["topics"]], ["Coding", "Everyday"])
                self.assertEqual(self.titles(f"/en/{key}/?category=everyday"), {"Plants en"})
                self.assertEqual(self.titles(f"/de/{key}/?category=everyday"), {"Plants de"})
                self.assertContains(self.client.get(f"/de/{key}/?category=alltag"), "aria-current=\"true\">Alltag</a>")

    def test_one_topic_alone_is_no_choice(self):
        self.publish("usecases", "Plants", self.garden)
        self.assertNotContains(self.client.get("/en/usecases/"), "filter-chips")

    def test_an_unknown_topic_shows_nothing_and_a_way_back(self):
        self.publish("usecases", "Plants", self.garden)
        page = self.client.get("/en/usecases/?category=nothing")
        self.assertEqual(list(page.context["object_list"]), [])
        self.assertContains(page, "Show all topics")

    def test_a_filtered_list_is_not_for_search_engines(self):
        self.publish("usecases", "Plants", self.garden)
        self.assertEqual(self.client.get("/en/usecases/").context["seo"].robots, "index,follow")
        self.assertEqual(self.client.get("/en/usecases/?category=everyday").context["seo"].robots, "noindex,follow")

    def test_the_catalogue_page_of_the_category_leads_to_the_example(self):
        self.publish("usecases", "Plants", self.garden)
        make_tool().categories.add(self.garden)
        self.assertContains(self.client.get("/en/catalog/?category=everyday"), "Plants en")


class TopicWorkflowTests(TopicsTestCase):
    def test_a_draft_changes_neither_the_filter_nor_the_page(self):
        example = self.publish("usecases", "Plants", self.garden)
        self.publish("usecases", "Bugs", self.code)
        with editing(fresh(example), actor=self.author, comment="topic") as session:
            session.obj.categories.set([self.code])
        self.assertEqual(self.titles("/en/usecases/?category=everyday"), {"Plants en"})
        self.assertEqual(self.titles("/en/usecases/?category=coding"), {"Bugs en"})

    def test_an_older_publication_does_not_take_over_a_draft_assignment(self):
        """What the migration is for."""
        example = self.publish("usecases", "Plants")
        structure = fresh(example).live_structure
        structure.pop("categories")
        UseCase.objects.filter(pk=example.pk).update(live_structure=structure)
        before = fresh(example).updated_at
        import_module(
            "usecases.migrations.0009_categories_and_optional_audience"
        ).record_that_no_category_is_published(apps, None)
        fresh(example).categories.set([self.garden])
        self.assertEqual(fresh(example).live_structure["categories"], [])
        self.assertEqual(fresh(example).updated_at, before)
        self.assertEqual(self.titles("/en/usecases/?category=everyday"), set())

    def test_the_audience_is_optional(self):
        example = make_content("usecases", self.author, languages=("en", "de"))
        for row in example.translations.all():
            row.persona = ""
            row.save()
        act(example, (SUBMIT, self.author), (APPROVE, self.editor), (PUBLISH, self.author))
        address = public_url(example)
        self.assertEqual(self.client.get(address).status_code, 200)
        self.assertNotContains(self.client.get("/en/usecases/"), "For whom:")

    def test_authors_assign_topics_in_the_studio(self):
        example = make_content("usecases", self.author)
        page = signed_in(self.author).get(f"/en/studio/content/usecases/{example.pk}/")
        self.assertContains(page, 'name="settings-categories"')
