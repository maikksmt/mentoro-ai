import json

from django.conf import settings
from django.test import TestCase
from django.urls import reverse
from django.utils.translation import override
from lxml import html


class AboutPageTests(TestCase):
    def tree(self, language):
        response = self.client.get(f"/{language}/about/")
        self.assertEqual(response.status_code, 200)
        return html.fromstring(response.content.decode())

    def test_each_language_has_its_own_text(self):
        for language, heading, promise in (
            ("en", "About MentoroAI", "A person checks every guide"),
            ("de", "Über MentoroAI", "Ein Mensch prüft jeden Leitfaden"),
        ):
            with self.subTest(language=language):
                tree = self.tree(language)
                self.assertEqual(tree.xpath("string(//h1)").strip(), heading)
                self.assertIn(promise, tree.xpath("string(//main)"))

    def test_it_names_the_contact_and_the_legal_notice(self):
        for language in ("en", "de"):
            links = self.tree(language).xpath("//main//a/@href")
            self.assertIn(f"mailto:{settings.SITE_CONTACT_EMAIL}", links)
            with override(language):
                self.assertIn(reverse("legal:legal-notice"), links)

    def test_it_is_about_the_publisher_and_every_page_leads_to_it(self):
        tree = self.tree("de")
        nodes = {}
        for script in tree.xpath("//script[@type='application/ld+json']"):
            data = json.loads(script.text)
            nodes.update({node["@type"]: node for node in data.get("@graph", [data])})
        self.assertEqual(nodes["AboutPage"]["mainEntity"], {"@id": nodes["Organization"]["@id"]})
        self.assertTrue(nodes["Organization"]["publishingPrinciples"].endswith("/de/about/"))
        home = html.fromstring(self.client.get("/de/").content.decode())
        self.assertIn("/de/about/", home.xpath("//footer//a/@href"))

    def test_it_is_in_the_sitemap(self):
        self.assertContains(self.client.get("/de/sitemap.xml"), "/de/about/")
