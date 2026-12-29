"""The page of the Prompt Studio as the server delivers it. What happens in
the editor is covered by the JavaScript tests and by ``e2e/prompt-studio.js``."""
from __future__ import annotations

import json
import re
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from lxml import html

from catalog.models import Tool
from core.editorial_content import editing
from prompt_studio.templatetags.prompt_studio import MODULE_FOLDER
from studio.tests.helpers import (
    ARCHIVE,
    act,
    make_content,
    make_people,
    make_published,
    make_tool,
    text_of,
)

URL = "/en/prompt-studio/"


def studio_data(response) -> dict:
    page = html.fromstring(response.content.decode())
    (script,) = page.xpath("//script[@id='prompt-studio-data']")
    return json.loads(script.text)


class WorkspaceTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        make_people(cls)

    def setUp(self):
        cache.clear()

    def data(self, query="", language="en") -> dict:
        return studio_data(self.client.get(f"/{language}/prompt-studio/{query}"))


class PageTests(WorkspaceTestCase):
    def test_both_languages_need_no_account(self):
        for language, text in (("en", "Finished prompt"), ("de", "Fertiger Prompt")):
            with self.subTest(language=language):
                response = self.client.get(f"/{language}/prompt-studio/")
                self.assertContains(response, text)
                self.assertContains(response, f'<html lang="{language}"')
                self.assertEqual(studio_data(response)["language"], language)

    def test_the_server_accepts_no_text(self):
        for method in ("post", "put", "patch", "delete"):
            with self.subTest(method=method):
                self.assertEqual(getattr(self.client, method)(URL).status_code, 405)

    def test_a_tool_with_a_german_name_only(self):
        tool = Tool.objects.create(slug="nur-deutsch")
        tool.create_translation("de", name="Nur Deutsch")
        for language in ("en", "de"):
            with self.subTest(language=language):
                response = self.client.get(f"/{language}/prompt-studio/?tool=nur-deutsch")
                self.assertContains(response, '<option value="Nur Deutsch">')
                self.assertEqual(studio_data(response)["tool"], "Nur Deutsch")

    def test_a_template_for_a_tool_with_a_german_name_only(self):
        tool = Tool.objects.create(slug="nur-deutsch")
        tool.create_translation("de", name="Nur Deutsch")
        prompt = make_published("prompts", self.author, self.editor, languages=("en",), tools=[tool])
        self.assertEqual(self.data(f"?template={prompt.slug}")["template"]["tool"], "Nur Deutsch")

    def test_no_field_of_the_page_belongs_to_a_form_that_would_send_it(self):
        page = html.fromstring(self.client.get(URL).content.decode())
        (studio,) = page.xpath("//*[@id='prompt-studio']")
        self.assertEqual(studio.xpath(".//form[not(@method='dialog')]"), [])
        self.assertEqual(studio.xpath("ancestor::form"), [])

    def test_scripts_may_not_send_anything(self):
        response = self.client.get(URL)
        policy = response["Content-Security-Policy"]
        self.assertIn("connect-src 'none'", policy)
        self.assertIn("form-action 'self'", policy)
        self.assertIn("img-src 'self' data:;", policy)
        self.assertEqual(response["Referrer-Policy"], "same-origin")

    def test_only_known_scripts_run(self):
        first, second = self.client.get(URL), self.client.get(URL)
        policy = first["Content-Security-Policy"]
        (sources,) = re.findall(r"script-src ([^;]*);", policy)
        self.assertNotIn("unsafe", sources)
        (nonce,) = re.findall(r"'nonce-([^']+)'", sources)
        self.assertNotIn(nonce, second["Content-Security-Policy"])
        page = html.fromstring(first.content.decode())
        for script in page.xpath("//script"):
            if script.get("type") in ("application/json", "application/ld+json"):
                continue
            with self.subTest(script=html.tostring(script)[:80]):
                if script.get("src"):
                    self.assertTrue(script.get("src").startswith("/"))
                else:
                    self.assertEqual(script.get("nonce"), nonce)
        self.assertEqual(page.xpath("//@*[starts-with(name(), 'on')]"), [])

    def test_no_other_page_keeps_a_hold_on_this_one(self):
        self.assertEqual(self.client.get(URL)["Cross-Origin-Opener-Policy"], "same-origin-allow-popups")
        self.assertEqual(self.client.get("/en/")["Cross-Origin-Opener-Policy"], "same-origin")
        self.assertIn("frame-ancestors 'none'", self.client.get(URL)["Content-Security-Policy"])

    @override_settings(DEBUG=False)
    def test_no_tag_manager_here_but_elsewhere(self):
        self.assertContains(self.client.get("/en/prompts/"), "googletagmanager.com")
        self.assertNotContains(self.client.get(URL), "googletagmanager.com")

    def test_search_engines_get_one_address_per_language(self):
        response = self.client.get(URL)
        page = html.fromstring(response.content.decode())
        self.assertTrue(page.xpath("string(//link[@rel='canonical']/@href)").endswith("/en/prompt-studio/"))
        alternates = {link.get("hreflang"): link.get("href") for link in page.xpath("//link[@hreflang]")}
        self.assertTrue(alternates["de"].endswith("/de/prompt-studio/"))
        self.assertTrue(alternates["en"].endswith("/en/prompt-studio/"))
        self.assertNotIn("noindex", page.xpath("string(//meta[@name='robots']/@content)"))
        for query in ("?template=x", "?tool=x"):
            page = html.fromstring(self.client.get(URL + query).content.decode())
            self.assertIn("noindex", page.xpath("string(//meta[@name='robots']/@content)"))
            self.assertTrue(page.xpath("string(//link[@rel='canonical']/@href)").endswith("/en/prompt-studio/"))

    def test_every_module_is_mapped_so_that_a_new_version_is_loaded(self):
        page = html.fromstring(self.client.get(URL).content.decode())
        (script,) = page.xpath("//script[@type='importmap']")
        mapped = json.loads(script.text)["imports"]
        directory = Path(settings.BASE_DIR) / "static" / MODULE_FOLDER
        self.assertEqual(len(mapped), len(list(directory.rglob("*.js"))))
        for name, target in mapped.items():
            self.assertRegex(target, r"\.[0-9a-f]{12}\.js$", name)

    def test_the_catalogue_speaks_the_language_of_the_page(self):
        response = self.client.get("/de/prompt-studio/")
        self.assertContains(response, 'src="/de/jsi18n/"')
        self.assertContains(self.client.get("/de/jsi18n/"), "Aufgabe und Ziel")

    def test_the_page_says_what_works_without_javascript(self):
        page = html.fromstring(self.client.get(URL).content.decode())
        (hint,) = page.xpath("//main//noscript")
        self.assertIn("JavaScript", hint.text_content())
        self.assertTrue(hint.xpath(".//a[@href='/en/prompts/']"))

    def test_more_tools_need_no_more_queries(self):
        make_tool()
        self.client.get(URL)
        one_tool = self.count_queries()
        for _number in range(4):
            make_tool()
        self.client.get(URL)
        self.assertEqual(self.count_queries(), one_tool)

    def count_queries(self) -> int:
        """Without the traffic of the cache, which the tests keep in a database table."""
        with CaptureQueriesContext(connection) as captured:
            self.client.get(URL)
        return len([query for query in captured if "cache_table" not in query["sql"] and "SAVEPOINT" not in query["sql"]])


class StartingPointTests(WorkspaceTestCase):
    """``?template=`` and ``?tool=`` hand over public things only."""

    def published(self, **kwargs):
        return make_published("prompts", self.author, self.editor, **kwargs)

    def test_the_published_text_of_the_language_is_handed_over(self):
        tool = make_tool("Handytool")
        prompt = self.published(title="Weekly report", languages=("en", "de"), tools=(tool,))
        for language in ("en", "de"):
            with self.subTest(language=language):
                template = self.data(f"?template={text_of(prompt, language).slug}", language)["template"]
                self.assertEqual(template["title"], f"Weekly report {language}")
                self.assertEqual(template["text"], f"Body {language}")
                self.assertEqual(template["tool"], "Handytool")
                self.assertEqual(self.client.get(template["url"]).status_code, 200)

    def test_a_draft_change_stays_private(self):
        prompt = self.published()
        slug = text_of(prompt).slug
        with editing(prompt, actor=self.author, comment="later") as session:
            text_of(session.obj).__class__.objects.filter(master=prompt).update(
                title="SECRET", body="<p>SECRET</p>", slug="secret-slug")
        data = self.data(f"?template={slug}")
        self.assertEqual(data["template"]["text"], "Body en")
        self.assertNotIn("SECRET", json.dumps(data))
        self.assertTrue(self.data("?template=secret-slug")["templateMissing"])

    def test_what_is_not_public_is_the_same_as_what_does_not_exist(self):
        draft = make_content("prompts", self.author)
        archived = act(self.published(), (ARCHIVE, self.author))
        english = self.published()
        cases = [("en", text_of(draft).slug), ("en", text_of(archived).slug), ("de", text_of(english).slug), ("en", "nothing")]
        for language, slug in cases:
            with self.subTest(language=language, slug=slug):
                data = self.data(f"?template={slug}", language)
                self.assertIsNone(data["template"])
                self.assertTrue(data["templateMissing"])

    def test_only_public_tools_are_offered(self):
        shown, hidden = make_tool("Shown"), make_tool("Hidden")
        Tool.objects.filter(pk=hidden.pk).update(published_at=timezone.now() + timedelta(days=1))
        response = self.client.get(f"{URL}?tool={hidden.slug}")
        self.assertContains(response, '<option value="Shown">')
        self.assertNotContains(response, "Hidden")
        self.assertTrue(studio_data(response)["toolMissing"])
        self.assertEqual(self.data(f"?tool={shown.slug}")["tool"], "Shown")

    def test_a_tool_that_takes_no_prompts_is_not_offered_and_named_as_such(self):
        tool = make_tool("Buttons only")
        Tool.objects.filter(pk=tool.pk).update(prompt_input="no")
        response = self.client.get(f"{URL}?tool={tool.slug}")
        self.assertNotContains(response, "Buttons only")
        self.assertTrue(studio_data(response)["toolWithoutPrompts"])
        self.assertFalse(self.data("?tool=nothing")["toolWithoutPrompts"])

    def test_a_hostile_text_cannot_leave_the_data_block(self):
        prompt = self.published()
        body = "<p>&lt;/script&gt;&lt;script&gt;alert(1)&lt;/script&gt;</p>"
        with editing(prompt, actor=self.author, comment="x") as session:
            session.obj.translations.update(body=body)
        prompt = act(prompt, ("submit_for_review", self.author), ("approve", self.editor), ("publish", self.author))
        response = self.client.get(f"{URL}?template={text_of(prompt).slug}")
        self.assertNotContains(response, "<script>alert(1)")
        self.assertEqual(studio_data(response)["template"]["text"], "</script><script>alert(1)</script>")

    def test_odd_input_is_no_error(self):
        for value in ("%00", "a" * 3000, "<b>", "../..", "%F0%9F%98%80"):
            with self.subTest(value=value[:10]):
                self.assertEqual(self.client.get(f"{URL}?template={value}&tool={value}").status_code, 200)


class CodeTests(TestCase):
    """Rules for the scripts that a reader of the page cannot see."""

    def test_nothing_is_evaluated_or_sent(self):
        directory = Path(settings.BASE_DIR) / "static" / MODULE_FOLDER
        forbidden = re.compile(
            r"(?:inner|outer)HTML\s*=[^=]|insertAdjacentHTML|document\.write|\beval\(|new Function|XMLHttpRequest|"
            r"sendBeacon|WebSocket|EventSource|dataLayer|gtag\(|document\.cookie|sessionStorage|"
            r"pushState|console\."
        )
        for path in directory.rglob("*.js"):
            with self.subTest(path=path.name):
                code = path.read_text("utf-8")
                self.assertIsNone(forbidden.search(code))
                # One module may send: the storage in the account, which users switch on.
                self.assertEqual(bool(re.search(r"\bfetch\(", code)), path.name == "account.js")
