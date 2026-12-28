"""Links to other websites open in a new tab, whoever wrote them."""
import re
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import translation
from django.utils.safestring import SafeString
from lxml import html

from core.richtext import render_content, render_page_content
from core.richtext.links import is_external
from glossary.models import GlossaryTerm
from studio.tests.helpers import (
    APPROVE,
    MODELS,
    PUBLISH,
    SUBMIT,
    act,
    edit,
    make_content,
    make_people,
    make_tool,
    public_url,
    signed_in,
    url_for,
)

OUTSIDE = '<p>See <a href="https://example.com/a?b=1&amp;c=2">there</a>.</p>'


def external_links(page: str):
    return [link for link in html.fromstring(page).xpath("//a[@href]") if is_external(link.get("href"))]


class AddressTests(SimpleTestCase):
    def test_other_websites_are_external(self):
        for url in ("https://example.com", "HTTP://Example.com/x", "//example.com/x", " https://example.com ",
                    "https://mentoro-ai.com.example.com/", "https://notmentoro-ai.com/", "https://example.com/?u=mentoro-ai.com"):
            with self.subTest(url=url):
                self.assertTrue(is_external(url))

    def test_mentoroai_and_everything_that_is_no_web_address_is_not(self):
        for url in ("", "/de/guides/", "guides/", "#part", "?q=x", "mailto:a@example.com", "data:text/plain,x", "http://[",
                    settings.SITE_URL, "https://mentoro-ai.com/de/", "https://WWW.mentoro-ai.com./x", "http://www.mentoro-ai.com:443/"):
            with self.subTest(url=url):
                self.assertFalse(is_external(url))


class RichTextTests(SimpleTestCase):
    def test_only_target_and_rel_of_external_links_change(self):
        for stored, shown in (
            (OUTSIDE, '<p>See <a href="https://example.com/a?b=1&amp;c=2" target="_blank" rel="noopener">there</a>.</p>'),
            ('<a class="btn" href="//example.com" target="_self" rel="nofollow" title="&quot;x&quot; > y">l</a>',
             '<a class="btn" href="//example.com" target="_blank" rel="nofollow noopener" title="&quot;x&quot; > y">l</a>'),
            ('<a href="https://example.com" target="_blank" rel="noopener">l</a>', None),
            ('<a href="/de/guides/">l</a><a href="#x">l</a><a href="mailto:a@example.com">l</a><a id="x">l</a>', None),
            ('<a href="https://www.mentoro-ai.com/de/">l</a>', None),
            ('<code>&lt;a href="https://example.com"&gt;</code>', None),
        ):
            with self.subTest(stored=stored):
                page, expected = (html.tostring(html.fragment_fromstring(text, create_parent=True))
                                  for text in (render_page_content(stored), shown or render_content(stored)))
                self.assertEqual(page, expected)

    def test_text_in_an_attribute_is_not_taken_for_a_link(self):
        text = """<img alt="<a href='https://example.com'>" src="/x.png"><img alt='<a href="https://example.com">' src="/x.png">"""
        self.assertEqual(render_page_content(text), render_content(text))

    def test_twice_is_the_same_as_once_and_still_safe(self):
        once = render_page_content(OUTSIDE + '<script>x</script><a href="javascript:x">l</a>')
        self.assertIsInstance(once, SafeString)
        self.assertNotIn("script", once)
        self.assertEqual(render_page_content(once), once)
        self.assertEqual(render_page_content(None), "")


class TemplateTests(SimpleTestCase):
    def test_no_template_has_an_external_link_without_a_new_tab(self):
        """E-mails are left out: there, the mail program decides."""
        root = Path(settings.BASE_DIR) / "templates"
        found = 0
        for path in root.rglob("*.html"):
            if path.relative_to(root).parts[0] == "emails":
                continue
            for tag in re.findall(r'<a\s[^>]*href="(?:https?:)?//[^>]*>', path.read_text()):
                found += 1
                with self.subTest(template=path.name, tag=tag):
                    self.assertIn('target="_blank"', tag)
                    self.assertRegex(tag, r'rel="[^"]*\bnoopener\b')
        self.assertTrue(found)


class PageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        make_people(cls)

    def setUp(self):
        translation.activate("en")

    def check(self, url, at_least=1, client=None):
        response = (client or self.client).get(url)
        self.assertEqual(response.status_code, 200, url)
        links = external_links(response.content.decode())
        self.assertGreaterEqual(len(links), at_least, url)
        for link in links:
            with self.subTest(url=url, href=link.get("href")):
                self.assertEqual(link.get("target"), "_blank")
                self.assertIn("noopener", link.get("rel", "").split())
        return [link.get("href") for link in links]

    def test_pages_of_the_website(self):
        for language in ("en", "de"):
            with translation.override(language):
                self.check(reverse("content:ai-history"), at_least=100)
                self.check(reverse("legal:copyright"), at_least=2)

    def test_editorial_content(self):
        target = "https://example.com/a?b=1&c=2"
        as_author = signed_in(self.author)
        for key in MODELS:
            obj = make_content(key, self.author)
            edit(as_author, obj, intro=OUTSIDE, body=OUTSIDE)
            self.assertEqual(self.check(url_for("content_preview", obj, "en"), client=as_author).count(target), 2)
            obj = act(obj, (SUBMIT, self.author))
            self.assertIn(target, self.check(url_for("review", obj), client=signed_in(self.editor)))
            obj = act(obj, (APPROVE, self.editor), (PUBLISH, self.author))
            links = self.check(public_url(obj))
            self.assertEqual(links.count(target), 2)
            if key == "guides":
                self.assertIn("https://example.com/", links, "card of a section")

    def test_tools_and_glossary(self):
        target = "https://example.com/a?b=1&c=2"
        tool = make_tool()
        tool.long_description = OUTSIDE
        tool.save()
        self.assertIn(target, self.check(tool.get_absolute_url()))
        term = GlossaryTerm.objects.create(term="Token", slug="token", language="en", short_definition="Short.", long_definition=OUTSIDE)
        self.assertIn(target, self.check(reverse("glossary:detail", kwargs={"slug": term.slug})))
