"""
What search engines and AI search are told about the public pages: which address
may be indexed, in which language, and what the structured data says. The rules
are in docs/SEO_GEO.md.
"""
import json
import re
from io import StringIO
from unittest.mock import patch
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.core.management import CommandError, call_command
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from lxml import html
from PIL import Image

from catalog.models import Category, Tool
from core.models.editorial import EditorialWorkflowMixin
from core.seo.audit import Audit
from core.templatetags.seo_extras import jsonld
from glossary.models import GlossaryTerm
from guides.models import Guide
from prompts.models import Prompt
from usecases.models import UseCase

SITE = settings.SITE_URL.rstrip("/")
OVERVIEWS = ("", "guides/", "glossary/", "catalog/", "usecases/", "prompts/", "prompt-studio/", "ai-history/", "what-to-find/", "about/")


class Page:
    def __init__(self, response):
        self.response = response
        self.tree = html.fromstring(response.content.decode())

    def one(self, xpath):
        found = self.tree.xpath(xpath)
        assert len(found) == 1, f"{xpath}: {found}"
        return str(found[0])

    @property
    def title(self):
        return self.one("//title/text()")

    @property
    def robots(self):
        return self.one("//meta[@name='robots']/@content")

    @property
    def canonical(self):
        return self.one("//link[@rel='canonical']/@href")

    @property
    def alternates(self):
        return {link.get("hreflang"): link.get("href") for link in self.tree.xpath("//link[@hreflang]")}

    @property
    def nodes(self):
        """Every node of the structured data by its type."""
        found = {}
        for script in self.tree.xpath("//script[@type='application/ld+json']"):
            data = json.loads(script.text)
            for node in data.get("@graph", [data]):
                found[node["@type"]] = node
        return found


class SeoTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.author = get_user_model().objects.create_user("ada", first_name="Ada", last_name="Beispiel")
        cls.tools = []
        for number in range(17):
            tool = Tool.objects.create(slug=f"tool-{number}", vendor="Example", website=f"https://example.com/{number}")
            for language in ("en", "de"):
                tool.create_translation(
                    language, name=f"Tool {number}", short_description=f"<p>Kurz {language} {number}.</p>",
                    long_description="<p>Viel <b>mehr</b> dazu.</p>",
                )
            cls.tools.append(tool)
        cls.big, cls.small = Category.objects.create(), Category.objects.create()
        for category, name in ((cls.big, "images"), (cls.small, "law")):
            category.create_translation("en", name=name.title(), slug=name)
            category.create_translation("de", name=f"{name.title()} DE", slug=f"{name}-de")
        cls.big.tools.set(cls.tools)
        cls.small.tools.set(cls.tools[:2])
        for language, name in (("en", "Token"), ("de", "Token DE")):
            GlossaryTerm.objects.create(
                term=name, slug=f"token-{language}", language=language, short_definition="A <unit> of text.",
                long_definition="<p>Models read tokens.</p>", translation_group="11111111-1111-4111-8111-111111111111",
            )
        GlossaryTerm.objects.bulk_create(
            GlossaryTerm(term=f"Word {n:02}", slug=f"word-{n}", language="en", short_definition=f"Meaning {n}")
            for n in range(55)
        )
        cls.content = {}
        for area, model in (("guides", Guide), ("prompts", Prompt), ("usecases", UseCase)):
            obj = model.objects.create(
                status=EditorialWorkflowMixin.STATUS_PUBLISHED, published_at=timezone.now(), author=cls.author,
            )
            for language in ("en", "de"):
                obj.create_translation(
                    language, title=f"Beispiel {area} {language}", intro=f"<p>Eine Einleitung für {area}.</p>", body="<p>Text.</p>",
                    slug=f"{area}-{language}",
                )
            cls.content[area] = obj

    def page(self, path, status=200):
        response = self.client.get(path)
        self.assertEqual(response.status_code, status, path)
        return Page(response)


class EveryPublicPageTests(SeoTestCase):
    def paths(self, language):
        yield from (f"/{language}/{area}" for area in OVERVIEWS)
        yield from (f"/{language}/{area}/{area}-{language}/" for area in self.content)
        yield f"/{language}/catalog/tool-3/"
        yield f"/{language}/glossary/token-{language}/"
        yield from (f"/{language}/legal/{name}/" for name in ("legal-notice", "privacy", "cookies", "terms", "copyright"))

    def test_one_address_one_language_and_a_way_to_the_other(self):
        for language, other in (("de", "en"), ("en", "de")):
            for path in self.paths(language):
                with self.subTest(path=path):
                    page = self.page(path)
                    self.assertEqual(page.robots, "index,follow")
                    self.assertEqual(page.canonical, SITE + path)
                    self.assertEqual(page.one("/html/@lang"), language)
                    self.assertEqual(page.one("//meta[@property='og:url']/@content"), page.canonical)
                    self.assertEqual(page.one("//meta[@property='og:title']/@content"), page.title)
                    self.assertTrue(page.one("//meta[@name='description']/@content"))
                    self.assertEqual(len(page.tree.xpath("//h1")), 1)
                    self.assertEqual(set(page.alternates), {"de", "en", "x-default"})
                    self.assertEqual(page.alternates[language], page.canonical)
                    self.assertEqual(page.alternates["x-default"], page.alternates["en"])
                    counterpart = self.page(urlsplit(page.alternates[other]).path)
                    self.assertEqual(counterpart.alternates[language], page.canonical)

    def test_every_page_of_the_sitemap_passes_its_own_check(self):
        out = StringIO()
        call_command("seo_check", "--links", stdout=out)
        self.assertRegex(out.getvalue(), r"\d+ pages, 0 errors, 0 warnings")

    def test_the_sitemap_lists_each_page_once(self):
        for language in ("de", "en"):
            xml = self.client.get(f"/{language}/sitemap.xml").content.decode()
            listed = [re.sub("^https?://[^/]+", "", url) for url in re.findall("<loc>(.*?)</loc>", xml)]
            self.assertEqual(len(listed), len(set(listed)))
            for path in self.paths(language):
                self.assertIn(path, listed)
            suffix = "-de" if language == "de" else ""
            self.assertIn(f"/{language}/catalog/?category=images{suffix}", listed)
            self.assertNotIn(f"/{language}/catalog/?category=law{suffix}", listed)


class AddressTests(SeoTestCase):
    def test_a_further_page_stands_for_itself(self):
        for path in ("/en/catalog/", "/en/glossary/"):
            with self.subTest(path=path):
                first, second = self.page(path), self.page(f"{path}?page=2")
                self.assertEqual(second.robots, "index,follow")
                self.assertEqual(second.canonical, f"{SITE}{path}?page=2")
                self.assertNotEqual(second.title, first.title)
                self.assertEqual(second.alternates, {})
                self.assertEqual(self.page(f"{path}?page=1").canonical, SITE + path)
                self.assertEqual(self.page(f"{path}?page=last").robots, "noindex,follow")

    def test_a_page_number_means_nothing_where_there_are_no_pages(self):
        self.assertEqual(self.page("/en/?page=2").canonical, f"{SITE}/en/")
        self.page("/en/catalog/?page=99", status=404)

    def test_searches_and_filters_are_not_indexed(self):
        for path, query in (
            ("/en/glossary/", "q=token"), ("/en/glossary/", "letter=T"), ("/en/glossary/", "category=x"),
            ("/en/glossary/", "letter=W&page=2"), ("/en/catalog/", "q=tool"), ("/en/catalog/", "free=1"),
            ("/en/prompts/", "tool=tool-1"), ("/en/prompt-studio/", "tool=tool-1"), ("/en/search/", "q=token"),
            ("/en/catalog/", "category=images&q=tool"), ("/en/catalog/", "category=images&free=1"),
            ("/en/catalog/", "category=law"), ("/en/catalog/", "category=unknown"),
        ):
            with self.subTest(path=path, query=query):
                response = self.client.get(f"{path}?{query}")
                if response.status_code == 404:
                    continue
                page = Page(response)
                self.assertEqual(page.robots, "noindex,follow")
                self.assertEqual(page.canonical, SITE + path)
                self.assertEqual(page.alternates, {})

    def test_a_campaign_does_not_change_the_page(self):
        page = self.page("/en/guides/?utm_source=x&q=")
        self.assertEqual((page.robots, page.canonical), ("index,follow", f"{SITE}/en/guides/"))

    def test_a_category_with_enough_tools_is_a_page_of_its_own(self):
        page = self.page("/de/catalog/?category=images-de")
        self.assertEqual(page.robots, "index,follow")
        self.assertEqual(page.canonical, f"{SITE}/de/catalog/?category=images-de")
        self.assertEqual(page.alternates["en"], f"{SITE}/en/catalog/?category=images")
        self.assertIn("Images DE", page.title)
        self.assertIn("Images DE", page.one("//h1/text()"))
        second = self.page("/de/catalog/?page=2&category=images-de")
        self.assertEqual(second.canonical, f"{SITE}/de/catalog/?category=images-de&page=2")

    def test_forms_and_accounts_are_not_indexed(self):
        for path in ("/accounts/login/", "/accounts/password/reset/", "/en/newsletter/", "/de/newsletter/unsubscribe/"):
            with self.subTest(path=path):
                page = self.page(path)
                self.assertEqual(page.robots, "noindex,follow")
                self.assertEqual(page.nodes, {})

    def test_errors_describe_no_page(self):
        for path, status in (("/en/nothing-here/", 404), ("/en/guides/nothing/", 404), ("/en/compare/", 410)):
            with self.subTest(path=path):
                page = self.page(path, status)
                self.assertEqual(page.robots, "noindex")
                self.assertEqual(page.tree.xpath("//link[@rel='canonical']"), [])

    def test_a_tool_without_a_translation_is_not_offered_as_one(self):
        tool = Tool.objects.create(slug="only-english")
        tool.create_translation("en", name="Only English")
        self.assertEqual(self.page("/de/catalog/only-english/").robots, "noindex,follow")
        english = self.page("/en/catalog/only-english/")
        self.assertEqual(english.robots, "index,follow")
        self.assertEqual(set(english.alternates), {"en", "x-default"})


class PublishedVersionTests(SeoTestCase):
    def test_a_draft_changes_nothing_for_search_engines(self):
        for area, obj in self.content.items():
            with self.subTest(area=area):
                obj.live_i18n = {
                    "en": {"slug": f"{area}-en", "title": "Online", "intro": "Online intro", "body": "Online body"},
                }
                obj.save()
                type(obj).objects.filter(pk=obj.pk).update(status=EditorialWorkflowMixin.STATUS_DRAFT, is_published=True)
                obj = type(obj).objects.get(pk=obj.pk)
                obj.set_current_language("en")
                obj.title, obj.slug, obj.intro = "Secret", f"secret-{area}", "Secret intro"
                obj.save()
                response = self.client.get(f"/en/{area}/{area}-en/")
                self.assertNotContains(response, "Secret")
                self.assertEqual(Page(response).title, "Online")
                self.assertNotContains(self.client.get(f"/en/{area}/"), "Secret")
                sitemap = self.client.get("/en/sitemap.xml").content.decode()
                self.assertIn(f"/en/{area}/{area}-en/</loc>", sitemap)
                self.assertNotIn(f"secret-{area}", sitemap)


class SharingImageTests(SeoTestCase):
    def picture(self, address):
        """The file behind an address, whether its name carries a hash or not."""
        name = re.sub(r"\.[0-9a-f]{12}(?=\.\w+$)", "", address.split("/static/")[1])
        self.assertTrue(address.startswith(SITE), address)
        self.assertIsNotNone(finders.find(name), name)
        with Image.open(finders.find(name)) as image:
            return name, image.size

    def test_a_page_without_a_picture_is_shared_in_its_language(self):
        for language in ("de", "en"):
            for path in ("", "catalog/", f"guides/guides-{language}/"):
                with self.subTest(language=language, path=path):
                    address = self.page(f"/{language}/{path}").one("//meta[@property='og:image']/@content")
                    self.assertEqual(self.picture(address), (f"img/og-{language}.png", (1200, 630)))

    def test_the_logo_of_the_publisher_has_the_size_it_claims(self):
        logo = self.page("/en/").nodes["Organization"]["logo"]
        self.assertEqual(self.picture(logo["url"]), ("img/logo-512.png", (logo["width"], logo["height"])))


class StructuredDataTests(SeoTestCase):
    def test_publisher_and_breadcrumbs_are_what_the_page_shows(self):
        page = self.page("/en/guides/guides-en/")
        nodes = page.nodes
        self.assertEqual(nodes["Organization"]["@id"], f"{SITE}/#organization")
        self.assertEqual(nodes["WebSite"]["publisher"], {"@id": f"{SITE}/#organization"})
        trail = nodes["BreadcrumbList"]["itemListElement"]
        self.assertEqual([entry["position"] for entry in trail], [1, 2, 3])
        self.assertEqual(trail[-1]["item"], page.canonical)
        shown = page.tree.xpath("//nav[contains(@class, 'breadcrumbs')]//li")
        self.assertEqual([entry["name"] for entry in trail], [item.text_content().strip() for item in shown])

    def test_an_article_names_author_and_dates_of_the_page(self):
        for area in ("guides", "usecases"):
            page = self.page(f"/de/{area}/{area}-de/")
            article = page.nodes["Article"]
            self.assertEqual(article["headline"], f"Beispiel {area} de")
            self.assertEqual(article["author"], {"@type": "Person", "name": "Ada Beispiel"})
            self.assertEqual(article["inLanguage"], "de")
            self.assertLessEqual(article["datePublished"], article["dateModified"])
            self.assertEqual(page.one("//meta[@property='og:type']/@content"), "article")
            self.assertIn("Ada Beispiel", page.tree.xpath("string(//main)"))

    def test_no_author_no_claim(self):
        Guide.objects.update(author=None)
        self.assertNotIn("author", self.page("/en/guides/guides-en/").nodes["Article"])

    def test_a_tool_is_its_vendors_and_has_no_invented_rating(self):
        Tool.objects.filter(slug="tool-3").update(rating="4.5")
        page = self.page("/de/catalog/tool-3/")
        tool = page.nodes["WebPage"]["mainEntity"]
        self.assertEqual((tool["name"], tool["url"]), ("Tool 3", "https://example.com/3"))
        self.assertEqual(tool["provider"]["name"], "Example")
        self.assertNotIn("Rating", page.response.content.decode().split("</head>")[0])
        self.assertEqual(page.one("//meta[@name='description']/@content"), "Kurz de 3. Viel mehr dazu.")

    def test_terms_and_glossary_refer_to_each_other(self):
        term = self.page("/en/glossary/token-en/").nodes["DefinedTerm"]
        glossary = self.page("/en/glossary/").nodes["CollectionPage"]["mainEntity"]
        self.assertEqual(term["inDefinedTermSet"]["@id"], glossary["@id"])
        self.assertIn(term["@id"], [entry["@id"] for entry in glossary["hasDefinedTerm"]])

    def test_lists_name_their_entries_in_order(self):
        entries = self.page("/en/catalog/?page=2").nodes["CollectionPage"]["mainEntity"]["itemListElement"]
        self.assertEqual([entry["position"] for entry in entries], [16, 17])

    def test_no_text_ends_the_script(self):
        text = jsonld({"name": "</script><script>alert(1)</script> & mehr"})
        self.assertNotIn("<", text)
        self.assertEqual(json.loads(text)["name"], "</script><script>alert(1)</script> & mehr")


class CrawlerFileTests(SeoTestCase):
    def test_robots_txt_blocks_only_views_of_the_same_entries(self):
        rules = [
            line.removeprefix("Disallow: ")
            for line in self.client.get("/robots.txt").content.decode().splitlines() if line.startswith("Disallow: ")
        ]

        def blocked(address):
            patterns = (re.escape(rule).replace(r"\*", ".*") for rule in rules)
            return any(re.match(pattern, address) for pattern in patterns)

        for address in (
            "/de/", "/de/catalog/?page=2", "/de/catalog/?category=x", "/de/catalog/?page=2&category=x", "/de/glossary/?page=2",
            "/de/glossary/token/", "/en/prompt-studio/", "/accounts/login/", "/en/newsletter/", "/static/css/output.css",
        ):
            self.assertFalse(blocked(address), address)
        for address in (
            "/de/glossary/?letter=A", "/de/glossary/?page=2&letter=A", "/en/search/?q=x", "/de/catalog/?category=x&q=y",
            "/en/prompt-studio/?tool=x", "/de/studio/", "/admin/", "/de/catalog/?free=1",
        ):
            self.assertTrue(blocked(address), address)

    def test_sitemap_index_and_favicon(self):
        index = self.client.get("/sitemap.xml")
        self.assertEqual(index["Content-Type"], "application/xml")
        self.assertEqual(re.findall("<loc>(.*?)</loc>", index.content.decode()), [
            f"{SITE}/de/sitemap.xml", f"{SITE}/en/sitemap.xml",
        ])
        self.assertIn("img/favicon", self.client.get("/favicon.ico")["Location"])


class AuditTests(SeoTestCase):
    def issues(self, path):
        return {(issue.level, issue.field) for issue in Audit(host="testserver", secure=False).check(path).issues}

    def test_a_healthy_page_has_no_findings_beyond_notes(self):
        self.assertFalse({entry for entry in self.issues("/en/guides/guides-en/") if entry[0] != "info"})

    def _with_head(self, head, path="/en/x/"):
        from django.http import HttpResponse

        answer = HttpResponse(f"<html lang='en'><head>{head}</head><body><h1>x</h1></body></html>")
        with patch.object(Client, "get", return_value=answer):
            return self.issues(path)

    def test_findings(self):
        self.assertIn(("error", "canonical"), self._with_head('<link rel="canonical" href="https://example.org/en/x/">'))
        self.assertIn(("error", "canonical"), self._with_head(f'<link rel="canonical" href="{SITE}/de/x/">'))
        self.assertIn(("error", "lang"), self._with_head("", "/de/x/"))
        self.assertIn(("error", "json-ld"), self._with_head('<script type="application/ld+json">{no</script>'))
        self.assertIn(("error", "hreflang"), self._with_head(f'<link rel="alternate" hreflang="de" href="{SITE}/de/x/">'))
        self.assertIn(("error", "sitemap"), self._with_head('<meta name="robots" content="noindex">', "/en/guides/"))

    def test_shared_titles_and_dead_links_are_found(self):
        GlossaryTerm.objects.create(
            term="Token", slug="token-again", language="en", short_definition="x",
            long_definition='<p>See <a href="/en/guides/gone/">this</a>.</p>',
        )
        audit = Audit(host="testserver", secure=False)
        results = [audit.check("/en/glossary/token-en/"), audit.check("/en/glossary/token-again/")]
        audit.compare(results)
        self.assertFalse(audit.check_links(results, limit=1))
        self.assertTrue(audit.check_links(results, limit=None))
        self.assertIn("title", {issue.field for issue in results[0].issues})
        self.assertIn("/en/guides/gone/", " ".join(issue.msg for issue in results[1].issues if issue.field == "links"))


class IndexNowTests(SeoTestCase):
    def run_command(self, *arguments):
        out = StringIO()
        call_command("submit_indexnow", *arguments, stdout=out)
        return out.getvalue()

    @override_settings(INDEXNOW_KEY="abcdef0123456789")
    def test_only_public_addresses_are_sent_and_only_when_asked(self):
        Guide.objects.create(status=EditorialWorkflowMixin.STATUS_DRAFT).create_translation(
            "en", title="Draft", intro="i", body="b", slug="a-draft",
        )
        with patch("core.management.commands.submit_indexnow.requests.post") as post:
            post.return_value.status_code = 202
            self.assertIn("Nothing was sent", self.run_command())
            post.assert_not_called()
            self.run_command("--apply")
        sent = post.call_args.kwargs["json"]
        self.assertEqual(sent["host"], urlsplit(SITE).netloc)
        self.assertIn(f"{SITE}/en/guides/guides-en/", sent["urlList"])
        self.assertNotIn("a-draft", " ".join(sent["urlList"]))
        for url in sent["urlList"]:
            self.assertEqual(self.client.get(url.removeprefix(SITE)).status_code, 200, url)

    def test_old_changes_and_a_missing_key(self):
        with self.assertRaisesMessage(CommandError, "INDEXNOW_KEY"):
            self.run_command("--apply")
        self.assertIn("Nothing has changed", self.run_command("--hours", "0"))

    @override_settings(INDEXNOW_KEY="abcdef0123456789")
    def test_a_refusal_is_reported(self):
        with patch("core.management.commands.submit_indexnow.requests.post") as post:
            post.return_value.status_code = 403
            with self.assertRaisesMessage(CommandError, "403"):
                self.run_command("--apply")
