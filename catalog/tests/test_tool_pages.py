"""A tool's page leads to the published guides and use cases that work with it."""
from __future__ import annotations

from django.core.cache import cache
from django.test import TestCase
from lxml import html

from core.editorial_content import editing
from studio.tests.helpers import (
    make_content,
    make_people,
    make_published,
    make_tool,
    public_url,
)


class PagesWithToolTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        make_people(cls)
        cls.tool, cls.other = make_tool("Alpha Tool"), make_tool("Beta Tool")

    def setUp(self):
        cache.clear()

    def links(self, tool, language="en") -> list[str]:
        response = self.client.get(f"/{language}/catalog/{tool.slug}/")
        self.assertEqual(response.status_code, 200)
        page = html.fromstring(response.content.decode())
        return page.xpath("//section[@aria-labelledby='tool-pages-title']//h3/a/@href")

    def test_guides_and_use_cases_in_the_language_of_the_page(self):
        pages = [
            make_published(kind, self.author, self.editor, title=f"About {kind}", languages=("en",), tools=[self.tool])
            for kind in ("guides", "usecases")
        ]
        self.assertEqual(self.links(self.tool), [public_url(page, "en") for page in pages])
        self.assertEqual(self.links(self.tool, "de"), [])
        self.assertEqual(self.links(self.other), [])

    def test_drafts_change_nothing(self):
        guide = make_published("guides", self.author, self.editor, title="Online", languages=("en",), tools=[self.tool])
        make_content("guides", self.author, title="Never published", tools=[self.tool])
        with editing(guide, actor=self.author, comment="tools") as session:
            session.obj.tools.set([self.other])
        self.assertEqual(self.links(self.tool), [public_url(guide, "en")])
        self.assertEqual(self.links(self.other), [])
