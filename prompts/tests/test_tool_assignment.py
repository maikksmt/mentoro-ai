"""Prompts by tool: the filter of the template library (#24) and the suitable
prompts on a tool's page (#23). Both read the published assignment only."""
from __future__ import annotations

import csv
import re
from datetime import timedelta
from io import StringIO
from unittest import mock

from django.core.cache import cache
from django.core.management import call_command
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from lxml import html
from reversion.models import Version

from catalog.management.commands import classify_tool_prompts
from catalog.models import Tool
from core.editorial_content import editing
from prompts.models import Prompt
from studio.tests.helpers import (
    APPROVE,
    ARCHIVE,
    PUBLISH,
    SUBMIT,
    act,
    edit,
    form_data,
    make_content,
    make_people,
    make_published,
    make_tool,
    public_url,
    url_for,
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
        """The cards of the library or the list beside a tool."""
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        page = html.fromstring(response.content.decode())
        return [" ".join(link.text_content().split()) for link in
                page.xpath("//main//*[contains(@class, 'editorial-card') or contains(@class, 'side-list')]//h3/a[contains(@href, '/prompts/')]")]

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


class ToolsWithoutPromptsTests(AssignmentTestCase):
    """``Tool.prompt_input``: what "no" takes away, and what stays."""

    def classify(self, value):
        Tool.objects.filter(pk=self.tool.pk).update(prompt_input=value)
        cache.clear()

    def test_only_no_takes_the_offers_away(self):
        prompt = self.published(tools=[self.tool, self.other])
        page, own = self.tool.get_absolute_url(language="en"), "?tool=" + self.tool.slug
        for value, fact in (("", None), ("yes", "Yes"), ("some", "Only in some functions")):
            self.classify(value)
            with self.subTest(value=value):
                response = self.client.get(page)
                self.assertContains(response, "/prompt-studio/" + own, count=1)
                self.assertContains(response, "Suitable prompts")
                self.assertEqual(self.client.get("/en/prompts/" + own).context["active_tool"], self.tool)
                self.assertIn(self.tool, self.client.get(public_url(prompt)).context["tools"])
                if fact:
                    self.assertContains(response, fact)
                else:
                    self.assertNotContains(response, "Takes prompts")
        self.classify("no")
        response = self.client.get(page)
        self.assertContains(response, "Takes prompts")
        self.assertNotContains(response, "/prompt-studio/" + own)
        self.assertNotContains(response, "Suitable prompts")
        library = self.client.get("/en/prompts/")
        self.assertEqual([tool.pk for tool in library.context["tools"]], [self.other.pk])
        self.assertEqual(self.titles("/en/prompts/" + own), [])
        self.assertEqual(self.client.get(public_url(prompt)).context["tools"], [self.other])

    def test_the_button_also_goes_without_a_website_of_the_provider(self):
        for website in ("", "https://example.com/"):
            Tool.objects.filter(pk=self.tool.pk).update(website=website)
            for value, shown in (("yes", 1), ("no", 0)):
                self.classify(value)
                with self.subTest(website=website, value=value):
                    page = self.client.get(self.tool.get_absolute_url(language="en")).content.decode()
                    self.assertEqual(page.count("/prompt-studio/?tool="), shown)

    def test_the_studio_refuses_a_new_assignment_and_keeps_an_old_one(self):
        self.classify("no")
        self.client.force_login(self.author)
        fresh_prompt, assigned = make_content("prompts", self.author), make_content("prompts", self.author, title="Old", tools=[self.tool])

        url = f"{url_for('content_edit', fresh_prompt)}?content=en"
        page = self.client.get(url)
        self.assertNotContains(page, "Alpha Tool")
        refused = self.client.post(url, {**form_data(page), "settings-tools": [self.tool.pk]})
        self.assertContains(refused, "takes no prompts", status_code=422)
        self.assertFalse(fresh_prompt.tools.exists())

        self.assertContains(self.client.get(f"{url_for('content_edit', assigned)}?content=en"), "please remove: Alpha Tool.")
        self.assertEqual(edit(self.client, assigned, title="Changed").status_code, 302)
        self.assertEqual(list(assigned.tools.all()), [self.tool])

    def test_guides_and_practical_examples_can_use_every_tool(self):
        self.classify("no")
        self.client.force_login(self.author)
        for key in ("guides", "usecases"):
            with self.subTest(key=key):
                self.assertContains(self.client.get(url_for("content_edit", make_content(key, self.author))), "Alpha Tool")


class ClassifyCommandTests(AssignmentTestCase):
    def run_command(self, *args) -> str:
        out = StringIO()
        entries = [(self.tool.slug, "no"), (self.other.slug, "yes"), ("gone", "some")]
        with mock.patch.object(classify_tool_prompts, "read_list", return_value=entries):
            call_command("classify_tool_prompts", *args, stdout=out)
        return out.getvalue()

    def test_without_apply_nothing_is_written(self):
        make_content("prompts", self.author, tools=[self.tool])
        out = self.run_command()
        self.assertIn("2 tools to be classified (nothing written", out)
        self.assertIn(f"check: {self.tool.slug} takes no prompts, but is assigned", out)
        self.assertFalse(Tool.objects.exclude(prompt_input="").exists())
        self.assertFalse(Version.objects.get_for_model(Tool).exists())

    def test_apply_keeps_decisions_dates_and_a_history_and_can_be_repeated(self):
        Tool.objects.filter(pk=self.other.pk).update(prompt_input="some")
        before = Tool.objects.get(pk=self.tool.pk).updated_at
        out = self.run_command("--apply")
        self.assertIn(f"{self.other.slug}: the Studio says some, the list yes", out)
        tool = Tool.objects.get(pk=self.tool.pk)
        self.assertEqual((tool.prompt_input, tool.updated_at), ("no", before))
        self.assertEqual(Tool.objects.get(pk=self.other.pk).prompt_input, "some")
        self.assertEqual(Version.objects.get_for_object(tool).count(), 2)
        self.assertIn("0 tools classified, 1 as intended, 2 left out", self.run_command("--apply"))
        self.assertEqual(Version.objects.get_for_object(tool).count(), 2)

    def test_the_list_itself_is_well_formed(self):
        with classify_tool_prompts.LIST.open(encoding="utf-8", newline="") as file:
            rows = list(csv.DictReader(file))
        self.assertEqual(len({row["tool"] for row in rows}), len(rows))
        for row in rows:
            with self.subTest(tool=row["tool"]):
                self.assertIn(row["prompt_input"], {"yes", "some", "no"})
                self.assertRegex(row["basis"], r"\A(templates|https://\S+)\Z")
                # A missing proof is no proof: "no" needs a page of the provider.
                self.assertFalse(row["prompt_input"] == "no" and row["basis"] == "templates")
