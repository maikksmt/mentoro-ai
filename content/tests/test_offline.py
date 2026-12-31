"""The help page without a connection, and the worker that keeps it."""
import json
import re
from pathlib import Path

from django.conf import settings
from django.test import TestCase, override_settings
from django.urls import get_resolver, reverse
from django.utils.translation import override
from lxml import html

from content.views.offline import AREAS
from studio.tests.helpers import make_people, signed_in

#: Below the language, and never answered by the worker.
PRIVATE = {"newsletter", "studio", "prompt-studio", "account", "editorial", "jsi18n", "sitemap.xml", "feed", "offline", "compare"}


class OfflineTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        make_people(cls)

    def worker(self):
        response = self.client.get("/service-worker.js")
        self.assertEqual(response.status_code, 200)
        return response, response.content.decode()

    def config(self):
        return json.loads(re.search(r"const CONFIG = (\{.*\});", self.worker()[1])[1])

    def test_the_help_page_speaks_both_languages_and_loads_nothing(self):
        for language, title in (("de", "Du bist anscheinend offline"), ("en", "You seem to be offline")):
            with self.subTest(language=language):
                response = self.client.get(f"/{language}/offline/")
                page = html.fromstring(response.content.decode())
                self.assertEqual((page.get("lang"), page.findtext(".//h1")), (language, title))
                self.assertEqual(page.xpath("//@src | //link/@href"), ["data:,"])
                self.assertNotRegex(response.content.decode(), r"url\(|@import")
                self.assertEqual(page.xpath("//a/@href"), ["", f"/{language}/"])
                self.assertEqual(response["X-Robots-Tag"], "noindex")

    def test_it_is_the_same_for_everyone(self):
        for path in ("/de/offline/", "/en/offline/", "/service-worker.js"):
            with self.subTest(path=path):
                visitor, author = self.client.get(path), signed_in(self.author).get(path, headers={"accept-language": "de"})
                self.assertEqual(visitor.content, author.content)
                self.assertFalse(visitor.cookies)
                self.assertNotIn("Cookie", visitor.get("Vary", ""))
                self.assertNotContains(visitor, "csrf")

    def test_the_colours_are_those_of_the_site(self):
        style = (Path(settings.BASE_DIR) / "assets/css/tokens.css").read_text()
        page = (Path(settings.BASE_DIR) / "templates/offline.html").read_text()
        for theme, block in (("light", page.split(":root {")[1]), ("dark", page.split('dark"] {')[1])):
            source = style.split(f'[data-theme="mentoroai-{theme}"]')[1].split("}")[0]
            colours = re.findall(r"--([\w-]+): (#\w+);", block.split("}")[0])
            self.assertEqual(len(colours), 5)
            for name, value in colours:
                self.assertIn(f"--color-{name}: {value};", source, f"{theme} {name}")

    def test_the_worker_is_checked_for_updates_and_may_answer_for_the_whole_site(self):
        response, _script = self.worker()
        self.assertEqual(response["Content-Type"], "text/javascript; charset=utf-8")
        self.assertIn("no-cache", response["Cache-Control"])
        self.assertEqual(self.config()["pages"], {"de": "/de/offline/", "en": "/en/offline/"})
        self.assertEqual(self.client.post("/service-worker.js").status_code, 405)

    def test_every_area_is_either_public_or_known_to_be_private(self):
        """A new area has to be decided on here before the worker answers for it."""
        with override("en"):
            prefix = next(pattern for pattern in get_resolver().url_patterns if hasattr(pattern.pattern, "language_prefix"))
            areas = {str(pattern.pattern).split("/")[0] for pattern in prefix.url_patterns} - {""}
        areas.add(reverse("content:ai-history").split("/")[2])
        self.assertEqual(set(AREAS) | PRIVATE, areas)
        self.assertFalse(set(AREAS) & PRIVATE)
        self.assertEqual(tuple(self.config()["areas"]), AREAS)

    def test_it_can_be_switched_off(self):
        with override_settings(OFFLINE_HELP=False):
            script = self.worker()[1]
        self.assertIn("unregister()", script)
        self.assertNotIn("'fetch'", script)
        self.assertNotIn("caches.open", script)

    def test_pages_register_it(self):
        for address in ("/en/", "/de/guides/", "/de/search/"):
            self.assertContains(self.client.get(address), 'data-service-worker="/service-worker.js"')

    def test_private_pages_do_not(self):
        for address in ("/accounts/login/", "/de/prompt-studio/", "/de/newsletter/"):
            response = self.client.get(address)
            self.assertContains(response, "js/site.js", msg_prefix=address)
            self.assertNotContains(response, "data-service-worker", msg_prefix=address)
