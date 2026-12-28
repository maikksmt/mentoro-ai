"""How readers find a tool: search, free filter, categories, similar tools."""
from datetime import timedelta

from django.core.cache import cache
from django.test import SimpleTestCase, TestCase
from django.utils import timezone, translation

from catalog import languages
from catalog.models import Category, Tool
from catalog.related import similar_tools
from studio.tests.helpers import (
    APPROVE,
    PUBLISH,
    SUBMIT,
    act,
    make_content,
    make_people,
    make_tool,
)


class FindingToolsTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        make_people(cls)

    def setUp(self):
        cache.clear()
        translation.activate("en")

    def tool(self, name, *categories, hidden=False, text="", **fields):
        tool = make_tool(name)
        tool.categories.add(*categories)
        if hidden:
            fields["published_at"] = timezone.now() + timedelta(days=1)
        Tool.objects.filter(pk=tool.pk).update(**fields or {"free_tier": False})
        if text:
            tool.translations.update(short_description=text)
        return Tool.objects.get(pk=tool.pk)

    def category(self, name, german=None):
        category = Category.objects.create()
        category.create_translation("en", name=name, slug=name.lower())
        category.create_translation("de", name=german or f"{name} de", slug=(german or f"{name}-de").lower())
        return category

    def listed(self, language="en", **params):
        page = self.client.get(f"/{language}/catalog/", params)
        self.assertEqual(page.status_code, 200)
        return [tool.pk for tool in page.context["object_list"]]


class SearchTests(FindingToolsTestCase):
    def test_words_are_found_not_parts_of_words(self):
        self.tool("Markup", text="Text with <strong>emphasis</strong>.")
        found = self.tool("Second", text="A strong editor.")
        self.assertEqual(self.listed(q="strong"), [found.pk])

    def test_the_category_counts_and_the_name_comes_first(self):
        by_category = self.tool("Second", self.category("Images", "Bilder"))
        by_name = self.tool("Images")
        self.tool("Third")
        self.assertEqual(self.listed(q="images"), [by_name.pk, by_category.pk])
        self.assertEqual(self.listed("de", q="Bilder"), [by_category.pk])

    def test_words_that_fit_every_tool_do_not_count(self):
        self.tool("First tool", text="An AI tool.")
        found = self.tool("Second tool", text="Plans a journey.")
        self.assertEqual(self.listed(q="AI tool journey"), [found.pk])
        self.assertEqual(self.listed(q="tool for taxes"), [])
        self.assertEqual(len(self.listed(q="tool")), 2)

    def test_a_part_of_a_name_or_provider_is_enough(self):
        by_name = self.tool("Photoroom")
        by_vendor = self.tool("Second", vendor="Roomworks")
        self.assertEqual(set(self.listed(q="room")), {by_name.pk, by_vendor.pk})

    def test_a_tool_without_the_language_is_found_by_its_name(self):
        tool = self.tool("Perplexity")
        tool.translations.filter(language_code="de").delete()
        self.assertEqual(self.listed("de", q="perplex"), [tool.pk])

    def test_hidden_tools_are_not_found(self):
        self.tool("Secret", self.category("Images"), hidden=True)
        self.assertEqual(self.listed(q="Secret"), [])
        self.assertEqual(self.listed(q="images"), [])

    def test_search_goes_with_the_filters(self):
        images = self.category("Images")
        found = self.tool("Editor one", images, free_tier=True)
        self.tool("Editor two", images)
        self.tool("Editor three", free_tier=True)
        self.assertEqual(self.listed(q="editor", category="images", free="1"), [found.pk])


class FilterTests(FindingToolsTestCase):
    def test_free_covers_every_way_a_tool_can_be_free(self):
        free = {self.tool("A", free_tier=True).pk, self.tool("B", pricing_model="free").pk, self.tool("C", pricing_model="freemium").pk}
        self.tool("D", pricing_model="subscription")
        self.assertEqual(set(self.listed(free="1")), free)

    def test_only_categories_with_public_tools_are_offered(self):
        used, _empty, hidden = self.category("Images"), self.category("Empty"), self.category("Hidden")
        self.tool("A", used)
        self.tool("B", hidden, hidden=True)
        page = self.client.get("/en/catalog/")
        self.assertEqual([category.pk for category in page.context["categories"]], [used.pk])
        # The address of an empty category still answers.
        self.assertEqual(self.client.get("/en/catalog/?category=empty").status_code, 200)

    def test_a_category_leads_to_its_published_guides(self):
        category = self.category("Images")
        self.tool("A", category)
        make_content("guides", self.author, title="Draft").categories.add(category)
        guide = make_content("guides", self.author, title="Make images")
        guide.categories.add(category)
        act(guide, (SUBMIT, self.author), (APPROVE, self.editor), (PUBLISH, self.author))
        page = self.client.get("/en/catalog/?category=images")
        self.assertContains(page, "Guides and practical examples on this topic")
        self.assertContains(page, "Make images")
        self.assertNotContains(page, "Draft")
        self.assertNotContains(self.client.get("/en/catalog/"), "Guides and practical examples on this topic")


class SimilarToolsTests(FindingToolsTestCase):
    def names(self, tool, language="en"):
        return [text.name for text in similar_tools(tool, language)]

    def setUp(self):
        super().setUp()
        self.broad, self.audio, self.video = self.category("Work"), self.category("Audio"), self.category("Video")
        self.others = [self.tool(f"Other {number}", self.broad) for number in range(6)]

    def test_a_rare_category_says_more_than_a_broad_one(self):
        tool = self.tool("Voice", self.broad, self.audio)
        self.tool("Sound", self.broad, self.audio)
        self.assertEqual(self.names(tool), ["Sound"])

    def test_the_closest_comes_first_and_three_are_enough(self):
        tool = self.tool("Voice", self.audio)
        self.tool("Both", self.audio, self.video)
        for number in range(3):
            self.tool(f"Sound {number}", self.audio)
        self.assertEqual(self.names(tool), ["Sound 0", "Sound 1", "Sound 2"])

    def test_nothing_in_common_means_no_suggestion(self):
        self.assertEqual(self.names(self.tool("Alone", self.video)), [])
        self.assertEqual(self.names(self.tool("Without")), [])

    def test_hidden_tools_are_never_suggested(self):
        tool = self.tool("Voice", self.audio)
        self.tool("Later", self.audio, hidden=True)
        self.assertEqual(self.names(tool), [])
        self.assertNotContains(self.client.get(tool.get_absolute_url()), "Later")


class LanguageTests(SimpleTestCase):
    def test_names_in_the_language_of_the_page_own_language_first(self):
        for active, expected in (("de", ["Deutsch", "Schwedisch", "Latein", "Weitere"]), ("en", ["Swedish", "German", "Latein", "More"])):
            with self.subTest(active=active), translation.override(active):
                self.assertEqual(languages.names(["sv", "+", "de", "Latein"])[0], expected[0])
                self.assertEqual(languages.names(["sv", "+", "de", "Latein"])[-1], expected[-1])
        self.assertEqual(languages.names([]), [])
        self.assertEqual(languages.names(None), [])

    def test_one_spelling_each_once_more_last(self):
        self.assertEqual(languages.normalized([" DE", "+", "de", "jp", "", "Latein"]), ["de", "ja", "Latein", "+"])
        with self.assertRaises(languages.UnknownLanguageCode):
            languages.normalized(["qq"])
