"""Prompts by tool: the filter of the template library (#24) and the suitable
prompts on a tool's page (#23). Both read the published assignment only."""
from __future__ import annotations

import re
from datetime import timedelta

from django.core.cache import cache
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from lxml import html

from catalog.models import Tool
from core.editorial_content import editing
from prompts.models import Prompt
from studio.tests.helpers import (
    APPROVE,
    ARCHIVE,
    PUBLISH,
    SUBMIT,
    act,
    make_content,
    make_people,
    make_published,
    make_tool,
    public_url,
)


class AssignmentTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        make_people(cls)
        cls.tool, cls.other = make_tool("Alpha Tool"), make_tool("Beta Tool")

    def setUp(self):
        cache.clear()

    def published(self, title="First title", *, tools=None, languages=("en",)):
        return make_published(
            "prompts", self.author, self.editor, title=title, languages=languages,
            tools=[self.tool] if tools is None else tools,
        )

    def titles(self, url) -> list[str]:
        """The cards of the library or of the section on a tool's page."""
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        page = html.fromstring(response.content.decode())
        return [" ".join(link.text_content().split()) for link in
                page.xpath("//main//article[contains(@class, 'editorial-card')]//h3/a[contains(@href, '/prompts/')]")]

    def change_draft(self, prompt, tools):
        with editing(prompt, actor=self.author, comment="tools") as session:
            session.obj.tools.set(tools)


class FilterTests(AssignmentTestCase):
    def url(self, tool=None, language="en", **query):
        extra = "".join(f"&{name}={value}" for name, value in query.items())
        return f"/{language}/prompts/?tool={(tool or self.tool).slug}{extra}"

    def test_only_prompts_for_the_tool_each_once(self):
        self.published("Both", tools=[self.tool, self.other])
        self.published("Alpha")
        self.published("Beta", tools=[self.other])
        self.published("None", tools=[])
        self.assertEqual(sorted(self.titles(self.url())), ["Alpha en", "Both en"])
        self.assertEqual(len(self.titles("/en/prompts/")), 4)

    def test_the_draft_assignment_counts_only_after_publication(self):
        prompt = self.published("Moved")
        self.change_draft(prompt, [self.other])
        self.assertEqual(self.titles(self.url()), ["Moved en"])
        self.assertEqual(self.titles(self.url(self.other)), [])
        act(prompt, (SUBMIT, self.author), (APPROVE, self.editor), (PUBLISH, self.author))
        self.assertEqual(self.titles(self.url()), [])
        self.assertEqual(self.titles(self.url(self.other)), ["Moved en"])

    def test_content_from_before_the_snapshot_uses_its_rows(self):
        prompt = self.published("Legacy")
        Prompt.objects.filter(pk=prompt.pk).update(live_structure=None)
        self.assertEqual(self.titles(self.url()), ["Legacy en"])

    def test_the_choice_offers_public_tools_with_a_public_prompt(self):
        self.published(tools=[self.tool])
        make_content("prompts", self.author, tools=[self.other])
        hidden = make_tool("Hidden Tool")
        self.published(tools=[hidden])
        Tool.objects.filter(pk=hidden.pk).update(published_at=timezone.now() + timedelta(days=1))
        page = html.fromstring(self.client.get("/en/prompts/").content.decode())
        options = [option.get("value") for option in page.xpath("//select[@name='tool']/option")]
        self.assertEqual(options, ["", self.tool.slug])
        self.assertNotIn(hidden.name, page.text_content())

    def test_an_unknown_or_hidden_tool_shows_an_empty_result_with_a_way_back(self):
        self.published()
        hidden = make_tool("Hidden Tool")
        Tool.objects.filter(pk=hidden.pk).update(published_at=timezone.now() + timedelta(days=1))
        for slug in ("nothing", hidden.slug, "%00", "a" * 500):
            with self.subTest(slug=slug[:10]):
                response = self.client.get(f"/en/prompts/?tool={slug}")
                self.assertEqual(response.status_code, 200)
                self.assertNotContains(response, "Hidden Tool")
                page = html.fromstring(response.content.decode())
                self.assertTrue(page.xpath("//main//*[contains(@class, 'empty-state')]//a[@href='.']"))

    def test_language_versions_are_kept_apart(self):
        self.published("English")
        self.assertEqual(self.titles(self.url(language="de")), [])

    def test_paging_keeps_the_filter(self):
        for number in range(17):
            self.published(f"Page {number}")
        response = self.client.get(self.url())
        links = set(re.findall(r'href="(\?[^"]*page=2[^"]*)"', response.content.decode()))
        self.assertTrue(links)
        for link in links:
            self.assertIn(f"tool={self.tool.slug}", link)
        first = self.titles(self.url())
        second = self.titles(self.url(page=2))
        self.assertEqual(len(set(first + second)), 17)

    def test_the_filter_adds_no_indexable_address(self):
        self.published()
        page = html.fromstring(self.client.get(self.url()).content.decode())
        self.assertIn("noindex", page.xpath("string(//meta[@name='robots']/@content)"))
        self.assertTrue(page.xpath("string(//link[@rel='canonical']/@href)").endswith("/en/prompts/"))
        self.assertNotIn("tool=", self.client.get("/en/sitemap.xml").content.decode())

    def test_more_prompts_need_no_more_queries(self):
        def queries():
            with CaptureQueriesContext(connection) as captured:
                self.client.get(self.url())
            return len([q for q in captured if "cache_table" not in q["sql"]])

        for number in range(2):
            self.published(f"A{number}")
        queries()  # fills the caches of the page's frame
        few = queries()
        for number in range(6):
            self.published(f"B{number}")
        self.assertEqual(queries(), few)

    def test_the_choice_works_without_javascript(self):
        self.published()
        page = html.fromstring(self.client.get("/en/prompts/").content.decode())
        (form,) = page.xpath("//form[.//select[@name='tool']]")
        self.assertEqual(form.get("method"), "get")
        self.assertTrue(form.xpath(".//button[not(@type) or @type='submit']"))
        self.assertTrue(page.xpath("//label[@for=//select[@name='tool']/@id]"))


class ToolPageTests(AssignmentTestCase):
    def url(self, language="en"):
        return f"/{language}/catalog/{self.tool.slug}/"

    def test_up_to_six_and_the_way_to_the_rest(self):
        for number in range(6):
            self.published(f"Prompt {number}")
        self.published("Elsewhere", tools=[self.other])
        self.assertEqual(self.titles(self.url()), [f"Prompt {number} en" for number in range(5, -1, -1)])
        self.assertNotContains(self.client.get(self.url()), f"/en/prompts/?tool={self.tool.slug}")
        self.published("Prompt 6")
        response = self.client.get(self.url())
        self.assertContains(response, f'href="/en/prompts/?tool={self.tool.slug}"')
        self.assertEqual(len(self.titles(self.url())), 6)
        self.assertEqual(len(self.titles(f"/en/prompts/?tool={self.tool.slug}")), 7)

    def test_nothing_suitable_means_no_section(self):
        self.published(tools=[self.other])
        make_content("prompts", self.author, tools=[self.tool])
        act(self.published("Old"), (ARCHIVE, self.author))
        self.assertNotContains(self.client.get(self.url()), "Suitable prompts")
        self.published("English")
        self.assertContains(self.client.get(self.url()), "Suitable prompts")
        self.assertNotContains(self.client.get(self.url("de")), "Passende Prompts")

    def test_a_draft_is_neither_added_nor_removed(self):
        stays, stranger = self.published("Stays"), self.published("Stranger", tools=[self.other])
        self.change_draft(stays, [])
        self.change_draft(stranger, [self.tool])
        with editing(stays, actor=self.author, comment="title") as session:
            session.obj.translations.update(title="SECRET title")
        self.assertEqual(self.titles(self.url()), ["Stays en"])


class AdaptTests(AssignmentTestCase):
    def test_the_template_leads_to_its_copy_in_the_studio(self):
        prompt = self.published(languages=("en", "de"))
        for language, label in (("en", "Adapt in the Prompt Studio"), ("de", "Im Prompt Studio anpassen")):
            with self.subTest(language=language):
                response = self.client.get(public_url(prompt, language))
                self.assertContains(response, label)
                page = html.fromstring(response.content.decode())
                (address,) = {link.get("href") for link in page.xpath("//a[contains(@href, '?template=')]")}
                self.assertTrue(address.startswith(f"/{language}/prompt-studio/?template="))
                self.assertContains(self.client.get(address), f"Body {language}")

    def test_the_area_navigation_is_on_every_page(self):
        prompt = self.published()
        for url in ("/en/prompt-studio/", "/en/prompts/", public_url(prompt)):
            with self.subTest(url=url):
                page = html.fromstring(self.client.get(url).content.decode())
                (nav,) = page.xpath("//nav[@aria-label='Prompt Studio']")
                self.assertEqual([" ".join(link.text_content().split()) for link in nav.xpath(".//a")],
                                 ["Create", "Improve", "Templates"])
