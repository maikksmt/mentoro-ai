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
therefore needs the fallback of the fields themselves (see the classes below).
"""
import json

from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone
from lxml import html

from catalog.models import Category, Tool
from search.services import search_site
from studio.tests.helpers import make_people, make_published, make_tool, public_url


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


class EveryCombinationOfLanguagesTests(TestCase):
    """
    A German-only, an English-only and a bilingual tool on every page that shows
    tools, in both languages: with the text of the page's language if there is
    one, otherwise with the other. The search and the sitemaps stay strict.
    """

    TEXTS = {  # noqa: RUF012
        "only-german": {"de": ("Nur Deutsch", "Kurzer Text.")},
        "only-english": {"en": ("English Alone", "Short text.")},
        "bilingual": {"de": ("Zweisprachig", "Beides auf Deutsch."), "en": ("Bilingual", "Both in English.")},
    }

    @classmethod
    def setUpTestData(cls):
        make_people(cls)
        category = Category.objects.create()
        category.create_translation("en", name="Audio", slug="audio")
        category.create_translation("de", name="Ton", slug="ton")
        cls.tools = {}
        for slug, texts in cls.TEXTS.items():
            tool = Tool.objects.create(slug=slug, is_featured=True)
            for language, (name, text) in texts.items():
                tool.create_translation(language, name=name, short_description=text, long_description=f"<p>{text}</p>")
            cls.tools[slug] = tool
        cls.neighbour = make_tool("Neighbour")
        for tool in (*cls.tools.values(), cls.neighbour):
            tool.categories.add(category)

    def setUp(self):
        cache.clear()

    def expected(self, language) -> dict[str, tuple[str, str]]:
        return {slug: texts.get(language) or next(iter(texts.values())) for slug, texts in self.TEXTS.items()}

    def each(self):
        """Every tool in both languages, with the name and text a visitor sees."""
        for language in ("en", "de"):
            for slug, (name, text) in self.expected(language).items():
                yield language, slug, name, text

    def page(self, url):
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200, url)
        return html.fromstring(response.content.decode())

    def structured_data(self, page) -> list[dict]:
        """All objects in the JSON-LD of a page, nested ones included."""
        def walk(value):
            if isinstance(value, dict):
                yield value
                value = list(value.values())
            if isinstance(value, list):
                for entry in value:
                    yield from walk(entry)

        return [entry for script in page.xpath("//script[@type='application/ld+json']") for entry in walk(json.loads(script.text))]

    def assertCards(self, url, language, css="tool-card"):
        """Each tool has one entry, with a name to click on and its text."""
        page = self.page(url)
        for slug, (name, text) in self.expected(language).items():
            with self.subTest(url=url, tool=slug):
                (card,) = page.xpath(f"//article[@class='{css}'][.//a[@href='/{language}/catalog/{slug}/']]")
                self.assertEqual(card.xpath(".//a[@class='card-link']")[0].text_content(), name)
                self.assertIn(text, card.text_content())
        return page

    def test_catalogue_and_its_structured_data(self):
        for language, category in (("en", "audio"), ("de", "ton")):
            for query in ("", f"?category={category}"):
                page = self.assertCards(f"/{language}/catalog/{query}", language)
                listed = {entry["url"].rstrip("/").rsplit("/", 1)[-1]: entry["name"]
                          for entry in self.structured_data(page) if entry.get("@type") == "ListItem" and "url" in entry}
                for slug, (name, _text) in self.expected(language).items():
                    self.assertEqual(listed[slug], name)

    def test_catalogue_finds_a_tool_by_its_name_in_any_language(self):
        for language in ("en", "de"):
            for slug, texts in self.TEXTS.items():
                for name, _text in texts.values():
                    with self.subTest(language=language, name=name):
                        response = self.client.get(f"/{language}/catalog/", {"q": name})
                        self.assertIn(slug, [tool.slug for tool in response.context["object_list"]])

    def test_similar_tools_and_homepage(self):
        for language in ("en", "de"):
            self.assertCards(self.neighbour.get_absolute_url(language), language, css="tool-entry")
            self.assertCards(f"/{language}/", language, css="tool-entry")

    def test_own_page(self):
        for language, slug, name, text in self.each():
            with self.subTest(language=language, tool=slug):
                page = self.page(f"/{language}/catalog/{slug}/")
                self.assertEqual(page.xpath("//h1")[0].text_content(), name)
                self.assertIn(name, page.xpath("//title")[0].text_content())
                self.assertIn(text, page.xpath("//meta[@name='description']/@content")[0])
                self.assertIn(text, page.xpath("//section[contains(@class, 'prose')]")[0].text_content())
                (tool,) = [entry for entry in self.structured_data(page) if entry.get("@type") == "SoftwareApplication"]
                self.assertEqual((tool["name"], tool["description"]), (name, text))
                # Only a page in its own language is for search engines.
                languages = set(self.TEXTS[slug])
                self.assertEqual("noindex" in "".join(page.xpath("//meta[@name='robots']/@content")), language not in languages)
                self.assertEqual(set(page.xpath("//link[@rel='alternate'][@hreflang]/@hreflang")) - {"x-default"}, languages)

    def test_prompt_studio(self):
        for language, slug, name, _text in self.each():
            with self.subTest(language=language, tool=slug):
                page = self.page(f"/{language}/prompt-studio/?tool={slug}")
                self.assertIn(name, page.xpath("//datalist[@id='ps-tools']/option/@value"))
                data = json.loads(page.xpath("//script[@id='prompt-studio-data']")[0].text)
                self.assertEqual((data["tool"], data["toolMissing"]), (name, False))

    def test_pages_that_recommend_tools(self):
        pages = {
            kind: make_published(kind, self.author, self.editor, title=f"About {kind}", languages=("en", "de"),
                                 tools=list(self.tools.values()))
            for kind in ("guides", "prompts", "usecases")
        }
        for language in ("en", "de"):
            names = {slug: name for slug, (name, _text) in self.expected(language).items()}
            for kind, content in pages.items():
                page = self.page(public_url(content, language))
                for slug, name in names.items():
                    with self.subTest(language=language, kind=kind, tool=slug):
                        links = page.xpath(f"//a[@href='/{language}/catalog/{slug}/']")
                        # Without the letter that stands for a missing logo.
                        self.assertIn(name, ["".join(link.xpath(".//text()[not(ancestor::*[@aria-hidden='true'])]")).strip() for link in links])
            example = self.structured_data(self.page(public_url(pages["usecases"], language)))
            mentioned = {entry["name"] for entry in example if entry.get("@type") == "SoftwareApplication"}
            self.assertEqual(mentioned, set(names.values()))
            options = self.page(f"/{language}/prompts/").xpath("//select[@name='tool']/option")
            offered = {option.get("value"): option.text_content().strip() for option in options}
            self.assertEqual({slug: offered[slug] for slug in names}, names)

    def test_search_stays_within_one_language(self):
        for language in ("en", "de"):
            for slug, texts in self.TEXTS.items():
                for name, _text in texts.values():
                    with self.subTest(language=language, name=name):
                        found = {result.url for result in search_site(raw_query=name, language_code=language).results}
                        expected = name == texts.get(language, ("",))[0]
                        self.assertEqual(f"/{language}/catalog/{slug}/" in found, expected)

    def test_sitemaps_stay_within_one_language(self):
        for language, slug, _name, _text in self.each():
            with self.subTest(language=language, tool=slug):
                sitemap = self.client.get(f"/{language}/sitemap.xml").content.decode()
                self.assertEqual(f"/{language}/catalog/{slug}/<" in sitemap, language in self.TEXTS[slug])

    def test_an_existing_translation_is_not_mixed_with_the_other_language(self):
        tool = Tool.objects.create(slug="partly")
        tool.create_translation("de", name="Teilweise", short_description="Nur auf Deutsch beschrieben.")
        tool.create_translation("en", name="Partly")
        response = self.client.get("/en/catalog/partly/")
        self.assertContains(response, "Partly")
        self.assertNotContains(response, "Nur auf Deutsch beschrieben.")

    def test_reading_creates_no_translation(self):
        for url in ("/en/catalog/", "/en/catalog/only-german/", "/en/prompt-studio/", "/de/catalog/only-english/"):
            self.page(url)
        for slug, texts in self.TEXTS.items():
            stored = Tool.objects.get(slug=slug).translations.values_list("language_code", flat=True)
            self.assertEqual(set(stored), set(texts))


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
                (link,) = page.xpath("//main//a[contains(@href, '?category=')]")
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
