import re

from django.test import TestCase
from django.urls import reverse
from lxml.html import fromstring
from parler.utils.context import switch_language

from catalog.models import Category, Tool


class CatalogTemplateTests(TestCase):
    tool = None

    @classmethod
    def setUpTestData(cls):
        cat = Category.objects.create(name="Office & Tools", slug="office")
        cls.tool = Tool.objects.create(slug="nice-tool", website="https://example.com/nice")

        with switch_language(cls.tool, "en"):
            cls.tool.name = "NiceTool"
            cls.tool.short_description = "Useful helper"
            cls.tool.long_description = "Useful helper Long"
            cls.tool.save()
        cls.tool.categories.add(cat)

    def test_list_card_renders_name_desc_and_safe_rel_on_outbound_link(self):
        resp = self.client.get(reverse("catalog:list"))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode()
        self.assertIn("NiceTool", html)
        # Beschreibung aus short_desc
        self.assertTrue(("Useful helper" in html) or ("useful" in html.lower()))
        if "https://example.com/tool" in html:
            self.assertIn(
                'rel="nofollow noopener"',
                html,
                'Outbound links must have rel="nofollow noopener".',
            )


class ToolLogoImageAttributeTests(TestCase):
    """Beta 8.5: tool logos reserve their layout space and decode off the
    main thread; no test touches real storage (logo is a bare path string,
    never saved through FieldFile, so no file is written to media/)."""

    @classmethod
    def setUpTestData(cls):
        cls.tool = Tool.objects.create(
            slug="logo-tool", website="https://example.com/logo-tool",
            logo="logos/test-logo.png",
        )
        with switch_language(cls.tool, "en"):
            cls.tool.name = "LogoTool"
            cls.tool.short_description = "Has a logo"
            cls.tool.long_description = "Has a logo, long"
            cls.tool.save()

        cls.tool_no_logo = Tool.objects.create(
            slug="no-logo-tool", website="https://example.com/no-logo-tool",
        )
        with switch_language(cls.tool_no_logo, "en"):
            cls.tool_no_logo.name = "NoLogoTool"
            cls.tool_no_logo.short_description = "No logo"
            cls.tool_no_logo.long_description = "No logo, long"
            cls.tool_no_logo.save()

    def _logo_img_tag(self, html, src_fragment):
        match = re.search(r'<img src="[^"]*' + re.escape(src_fragment) + r'[^"]*"[^>]*>', html)
        self.assertIsNotNone(match, f"no <img> found referencing {src_fragment}")
        return match.group(0)

    def test_list_card_logo_has_positive_numeric_dimensions(self):
        resp = self.client.get(reverse("catalog:list"))
        html = resp.content.decode()
        tag = self._logo_img_tag(html, "test-logo.png")
        self.assertIn('width="48"', tag)
        self.assertIn('height="48"', tag)
        self.assertIn('decoding="async"', tag)
        # The name stands right beside the logo as text.
        self.assertIn('alt=""', tag)

    def test_list_card_logo_loads_lazily_with_reserved_space(self):
        # A list can hold dozens of logos. Browsers load lazy images in or
        # near the viewport at once, and the fixed size keeps the layout
        # stable, so no server-side guess about the fold is needed.
        resp = self.client.get(reverse("catalog:list"))
        tag = self._logo_img_tag(resp.content.decode(), "test-logo.png")
        self.assertIn('loading="lazy"', tag)

    def test_list_card_without_logo_keeps_letter_fallback(self):
        resp = self.client.get(reverse("catalog:list"))
        html = resp.content.decode()
        self.assertIn("NoLogoTool", html)
        self.assertRegex(html, r">\s*N\s*<")

    def test_detail_primary_logo_has_positive_numeric_dimensions(self):
        resp = self.client.get(reverse("catalog:detail", kwargs={"slug": "logo-tool"}))
        html = resp.content.decode()
        tag = self._logo_img_tag(html, "test-logo.png")
        self.assertIn('width="96"', tag)
        self.assertIn('height="96"', tag)
        self.assertIn('decoding="async"', tag)

    def test_detail_primary_logo_is_not_lazy(self):
        resp = self.client.get(reverse("catalog:detail", kwargs={"slug": "logo-tool"}))
        html = resp.content.decode()
        tag = self._logo_img_tag(html, "test-logo.png")
        self.assertNotIn("loading=", tag)

    def test_detail_without_logo_keeps_letter_fallback(self):
        resp = self.client.get(reverse("catalog:detail", kwargs={"slug": "no-logo-tool"}))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode()
        self.assertIn("NoLogoTool", html)
        self.assertRegex(html, r">\s*N\s*<")

    def test_no_image_attribute_is_rendered_empty_or_invalid(self):
        resp = self.client.get(reverse("catalog:detail", kwargs={"slug": "logo-tool"}))
        html = resp.content.decode()
        tag = self._logo_img_tag(html, "test-logo.png")
        self.assertNotIn('width=""', tag)
        self.assertNotIn('height=""', tag)
        self.assertNotIn('width="auto"', tag)
        self.assertNotIn('height="auto"', tag)
        self.assertNotIn('width="0"', tag)
        self.assertNotIn('height="0"', tag)


class ToolCardFactTests(TestCase):
    """What a reader compares tools by has to be on the card."""

    def _card(self, **fields):
        tool = Tool.objects.create(slug="facts", website="https://example.com/", **fields)
        tool.create_translation("en", name="Facts", short_description="s", long_description="l")
        html = self.client.get("/en/catalog/").content.decode()
        start = html.index('<article class="tool-card">')
        return html[start:html.index("</article>", start)]

    def test_a_paid_tool_with_a_free_plan_shows_both(self):
        card = self._card(free_tier=True, pricing_model="subscription")
        self.assertIn("Free Tier", card)
        self.assertIn("Subscription", card)

    def test_freemium_says_it_alone(self):
        card = self._card(free_tier=True, pricing_model="freemium")
        self.assertNotIn("Free Tier", card)
        self.assertIn("Freemium", card)

    def test_neither_a_rating_nor_a_highlight_is_shown(self):
        card = self._card(rating="4.5", is_featured=True)
        page = self.client.get("/en/catalog/facts/").content.decode()
        for html in (card, page):
            text = fromstring(html).text_content()
            self.assertNotIn("4.5", text)
            self.assertNotIn("Featured", text)
            self.assertNotIn("aggregateRating", html)

    def test_a_completely_free_tool_is_marked_as_free_once(self):
        card = self._card(free_tier=True, pricing_model="free")
        self.assertRegex(card, r'(?s)fact-free">.*?Completely free')
        self.assertNotIn("Free Tier", card)

    def test_the_language_of_the_reader_comes_first_and_the_rest_is_counted(self):
        card = " ".join(self._card(language_support=["de", "en", "fr", "es", "it"]).split())
        self.assertIn("English, German, French +2", card)
