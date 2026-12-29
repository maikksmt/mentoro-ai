"""
Beta 8.8: documents Tool's current, deliberate cross-language fallback
behavior. Tool.slug is a SHARED (non-translated) model field - unlike
Prompt/Guide/Comparison, a Tool has exactly one URL regardless of language,
so "wrong-language detail page under the wrong prefix" is not a coherent
bug category here. Combined with PARLER_LANGUAGES' project-wide
hide_untranslated=False, an EN-only tool is expected to keep showing
(via fallback content) on the German catalog rather than disappearing.
This is intentionally NOT changed in Beta 8.8 - see the slice report.

Parler falls back to English only. A German-only tool on the English pages
therefore needs the fallback of the fields themselves (GermanOnly* below).
"""
from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone
from lxml import html

from catalog.models import Category, Tool
from studio.tests.helpers import make_people, make_published, make_tool


class ToolLanguageFallbackIsIntentionalTests(TestCase):
    def test_slug_is_a_shared_field_not_a_translated_one(self):
        translated_field_names = {f.name for f in Tool._parler_meta.root_model._meta.get_fields()}
        self.assertNotIn("slug", translated_field_names)

    def test_en_only_tool_still_appears_on_the_german_catalog_list(self):
        from django.test import RequestFactory
        from django.utils import translation

        from catalog.views import ToolListView

        t = Tool.objects.create(slug="en-only-fallback-tool", published_at=timezone.now())
        t.create_translation("en", name="EN Only Tool")

        with translation.override("de"):
            request = RequestFactory().get("/catalog/")
            view = ToolListView()
            view.request = request
            self.assertTrue(view.get_queryset().filter(pk=t.pk).exists())

    def test_en_only_tool_detail_page_still_renders_under_german_prefix(self):
        t = Tool.objects.create(slug="en-only-fallback-detail", published_at=timezone.now())
        t.create_translation("en", name="EN Only Detail Tool")

        resp = self.client.get("/de/catalog/en-only-fallback-detail/")
        self.assertEqual(resp.status_code, 200)


class GermanOnlyToolOnEnglishPagesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        make_people(cls)
        cls.category = Category.objects.create()
        cls.category.create_translation("en", name="Audio", slug="audio")
        cls.category.create_translation("de", name="Ton", slug="ton")
        cls.tool = Tool.objects.create(slug="nur-deutsch", is_featured=True)
        cls.tool.create_translation("de", name="Nur Deutsch", short_description="Kurzer Text.")
        cls.other = make_tool("Both Languages")
        for tool in (cls.tool, cls.other):
            tool.categories.add(cls.category)

    def setUp(self):
        cache.clear()

    def assertCard(self, url):
        """The card of the tool has a name to click on and its text."""
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        page = html.fromstring(response.content.decode())
        (link,) = page.xpath("//article[contains(@class, 'tool-card')]//a[@class='card-link'][contains(@href, 'nur-deutsch')]")
        self.assertEqual(link.get("href"), "/en/catalog/nur-deutsch/")
        self.assertEqual(link.text_content(), "Nur Deutsch")
        self.assertContains(response, "Kurzer Text.")
        return response

    def test_catalogue(self):
        for query in ("", "?q=Deutsch", "?category=audio"):
            with self.subTest(query=query):
                self.assertCard(f"/en/catalog/{query}")
        # In the structured data as well.
        self.assertContains(self.client.get("/en/catalog/"), '"name":"Nur Deutsch"')

    def test_similar_tools(self):
        self.assertCard(f"/en/catalog/{self.other.slug}/")

    def test_homepage(self):
        self.assertCard("/en/")

    def test_own_page_stays_out_of_search_engines(self):
        response = self.client.get("/en/catalog/nur-deutsch/")
        page = html.fromstring(response.content.decode())
        self.assertEqual(page.xpath("//h1")[0].text_content(), "Nur Deutsch")
        self.assertEqual(page.xpath("//meta[@name='robots']/@content"), ["noindex,follow"])

    def test_tool_filter_and_page_of_a_prompt(self):
        prompt = make_published("prompts", self.author, self.editor, title="Speak", languages=("en",), tools=[self.tool])
        for url in ("/en/prompts/", prompt.get_absolute_url()):
            with self.subTest(url=url):
                self.assertContains(self.client.get(url), "Nur Deutsch")

    def test_an_existing_translation_is_not_mixed_with_the_other_language(self):
        tool = Tool.objects.create(slug="partly")
        tool.create_translation("de", name="Teilweise", short_description="Nur auf Deutsch beschrieben.")
        tool.create_translation("en", name="Partly")
        response = self.client.get("/en/catalog/partly/")
        self.assertContains(response, "Partly")
        self.assertNotContains(response, "Nur auf Deutsch beschrieben.")


class GermanOnlyCategoryOnEnglishPagesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        make_people(cls)
        cls.category = Category.objects.create()
        cls.category.create_translation("de", name="Ton", slug="ton")
        cls.tool = make_tool("Both Languages")
        cls.tool.categories.add(cls.category)

    def setUp(self):
        cache.clear()

    def test_tool_pages_name_and_link_it(self):
        for url in ("/en/catalog/", self.tool.get_absolute_url("en")):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                page = html.fromstring(response.content.decode())
                (link,) = page.xpath("//a[contains(@class, 'tag-link')]")
                self.assertEqual(link.text_content(), "Ton")
                self.assertTrue(link.get("href").endswith("?category=ton"))

    def test_lists_filtered_by_it(self):
        guide = make_published("guides", self.author, self.editor, title="About sound", languages=("en",))
        guide.categories.add(self.category)
        type(guide).objects.filter(pk=guide.pk).update(live_structure=None)
        self.assertContains(self.client.get("/en/catalog/?category=ton"), "Both Languages")
        guides = self.client.get("/en/guides/?category=ton")
        self.assertContains(guides, "About sound")
        self.assertContains(guides, '<h2 class="sr-only">Ton</h2>', html=True)
