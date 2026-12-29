"""RSS and Atom follow what is published, through the whole life of a content."""
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime

from django.conf import settings
from django.utils import timezone
from lxml import etree, html

from core.feeds import MAX_ENTRIES
from core.live_structure import build_live_structure
from studio.tests.helpers import (
    APPROVE,
    ARCHIVE,
    MODELS,
    RESTORE,
    SUBMIT,
    act,
    edit,
    fresh,
    make_content,
    make_published,
    make_submitted,
    public_url,
    signed_in,
)
from studio.tests.test_planned_publication import ahead, pass_time, plan, run
from studio.tests.test_workflow import WorkflowTestCase

ATOM = "{http://www.w3.org/2005/Atom}"


class FeedTests(WorkflowTestCase):
    def feed(self, kind="rss", language="en"):
        response = self.client.get(f"/{language}/feed/{kind}.xml")
        self.assertEqual(response.status_code, 200)
        return response, etree.fromstring(response.content)

    def entries(self, kind="rss", language="en"):
        """[(identifier, title, address, published, updated)], as a reader sees them."""
        _response, root = self.feed(kind, language)
        if kind == "rss":
            return [(item.findtext("guid"), item.findtext("title"), item.findtext("link"),
                     parsedate_to_datetime(item.findtext("pubDate")),
                     datetime.fromisoformat(item.findtext(f"{ATOM}updated"))) for item in root.iter("item")]
        return [(item.findtext(f"{ATOM}id"), item.findtext(f"{ATOM}title"), item.find(f"{ATOM}link").get("href"),
                 datetime.fromisoformat(item.findtext(f"{ATOM}published")),
                 datetime.fromisoformat(item.findtext(f"{ATOM}updated"))) for item in root.iter(f"{ATOM}entry")]

    def titles(self, language="en"):
        return [entry[1] for entry in self.entries(language=language)]

    def test_both_formats_name_the_same_published_content_in_the_language_of_the_address(self):
        published = {key: make_published(key, self.author, self.editor, title=key, languages=("en", "de")) for key in MODELS}
        for language in ("en", "de"):
            rss, atom = self.entries("rss", language), self.entries("atom", language)
            self.assertEqual([entry[:3] for entry in rss], [entry[:3] for entry in atom])
            self.assertEqual({entry[1] for entry in rss}, {f"{key} {language}" for key in MODELS})
            self.assertEqual({entry[2] for entry in rss},
                             {settings.SITE_URL + public_url(obj, language) for obj in published.values()})
        ids = [entry[0] for language in ("en", "de") for entry in self.entries(language=language)]
        self.assertEqual(len(set(ids)), 2 * len(MODELS))

    def test_form_and_headers(self):
        make_published("guides", self.author, self.editor, title='Q&A: <b>"Models"</b>', languages=("en", "de"))
        response, rss = self.feed("rss", "de")
        self.assertEqual(response["Content-Type"], "application/rss+xml; charset=utf-8")
        self.assertEqual((rss.tag, rss.get("version"), rss.findtext("channel/language")), ("rss", "2.0", "de"))
        self.assertEqual(rss.find(f"channel/{ATOM}link").get("href"), f"{settings.SITE_URL}/de/feed/rss.xml")
        self.assertEqual(rss.findtext("channel/link"), f"{settings.SITE_URL}/de/")
        self.assertEqual(rss.findtext("channel/item/title"), 'Q&A: <b>"Models"</b> de')
        self.assertEqual(rss.findtext("channel/item/description"), "Intro de")
        self.assertEqual(rss.find("channel/item/guid").get("isPermaLink"), "false")
        response, atom = self.feed("atom")
        self.assertEqual(response["Content-Type"], "application/atom+xml; charset=utf-8")
        self.assertEqual(atom.tag, f"{ATOM}feed")
        self.assertEqual({link.get("rel"): link.get("href") for link in atom.findall(f"{ATOM}link")},
                         {"alternate": f"{settings.SITE_URL}/en/", "self": f"{settings.SITE_URL}/en/feed/atom.xml"})
        self.assertTrue(atom.findtext(f"{ATOM}author/{ATOM}name"))
        # The same for everyone: no session, no cookie.
        self.assertFalse(response.cookies)
        self.assertNotIn("Cookie", response.get("Vary", ""))

    def test_nothing_shows_before_publication(self):
        for key in MODELS:
            make_content(key, self.author)
            make_submitted(key, self.author)
            act(make_submitted(key, self.author), (APPROVE, self.editor))
        self.assertEqual(self.entries("rss") + self.entries("atom"), [])

    def test_planned_content_shows_with_its_publication_and_that_date(self):
        obj = act(make_submitted("guides", self.author), (APPROVE, self.editor))
        plan(obj, ahead(), self.author)
        run()
        self.assertEqual(self.entries(), [])
        pass_time(obj)
        # The date has passed, but nothing has published it yet.
        self.assertEqual(self.entries(), [])
        before = timezone.now().replace(microsecond=0)
        run()
        ((_guid, _title, _url, published, _updated),) = self.entries()
        self.assertGreaterEqual(published, before)

    def test_only_a_new_publication_changes_an_entry(self):
        for key in MODELS:
            with self.subTest(type=key):
                obj = make_published(key, self.author, self.editor, title=key)
                (before,) = [entry for entry in self.entries("atom") if key in entry[1]]
                edit(signed_in(self.author), obj, title="Changed", slug=f"changed-{key}")
                fresh(obj).save()
                self.assertIn(before, self.entries("atom"))
                plan(act(obj, (SUBMIT, self.author), (APPROVE, self.editor)), ahead(), self.author)
                run()
                self.assertIn(before, self.entries("atom"))
                pass_time(obj)
                run()
                after = self.entries("atom")[0]
                self.assertEqual((after[0], after[1], after[3]), (before[0], "Changed", before[3]))
                self.assertTrue(after[2].endswith(f"/changed-{key}/"))
                self.assertGreater(after[4], before[4])

    def test_withdrawn_content_is_gone_also_for_a_reader_that_asks_what_is_new(self):
        make_published("guides", self.author, self.editor, title="Newest")
        obj = make_published("prompts", self.author, self.editor, title="Withdrawn")
        # The older one, so that the date of the feed would stay the same.
        type(obj)._default_manager.filter(pk=obj.pk).update(live_structure=build_live_structure(
            obj, updated_at=timezone.now() - timedelta(days=9)))
        first = self.client.get("/en/feed/rss.xml")
        self.assertIn(b"Withdrawn", first.content)
        self.assertEqual(first["Cache-Control"], "public, no-cache")
        self.assertNotIn("Last-Modified", first)
        again = {"HTTP_IF_NONE_MATCH": first["ETag"]}
        self.assertEqual(self.client.get("/en/feed/rss.xml", **again).status_code, 304)
        act(obj, (ARCHIVE, self.admin))
        second = self.client.get("/en/feed/rss.xml", **again)
        self.assertEqual(second.status_code, 200)
        self.assertNotIn(b"Withdrawn", second.content)
        act(obj, (RESTORE, self.admin))
        self.assertEqual(self.titles(), ["Newest en"])

    def test_a_language_shows_only_what_was_published_in_it(self):
        obj = make_published("usecases", self.author, self.editor, title="Example")
        obj.create_translation("de", title="Entwurf", slug="entwurf", intro="", body="", persona="")
        self.assertEqual((self.titles("en"), self.titles("de")), (["Example en"], []))

    def test_content_without_a_dated_snapshot_counts_from_its_publication(self):
        obj = make_published("guides", self.author, self.editor)
        date = timezone.now() - timedelta(days=40)
        type(obj)._default_manager.filter(pk=obj.pk).update(live_structure=None, published_at=date)
        ((_guid, _title, _url, _published, updated),) = self.entries()
        self.assertEqual(updated, date)

    def test_the_number_of_entries_and_queries_is_limited(self):
        obj = make_published("prompts", self.author, self.editor)
        row = type(obj)._default_manager.filter(pk=obj.pk).values().get()
        snapshot = row.pop("live_i18n")
        row.pop("id")
        type(obj)._default_manager.bulk_create(
            type(obj)(**row, live_i18n={"en": {**snapshot["en"], "slug": f"copy-{number}", "public_slug": f"copy-{number}"}})
            for number in range(MAX_ENTRIES + 5))
        self.client.get("/en/feed/rss.xml")  # fills the cache of the site's address
        with self.assertNumQueries(4):  # one for each type, one for the texts of the prompts
            self.assertEqual(len(self.entries()), MAX_ENTRIES)

    def test_public_pages_announce_the_feeds_and_link_them(self):
        obj = make_published("guides", self.author, self.editor, languages=("en", "de"))
        for language in ("en", "de"):
            for path in (f"/{language}/", public_url(obj, language), f"/{language}/newsletter/"):
                page = html.fromstring(self.client.get(path).content.decode())
                found = {link.get("type"): link.get("href") for link in page.xpath("//link[@rel='alternate'][@type]")}
                self.assertEqual(found, {"application/rss+xml": f"/{language}/feed/rss.xml",
                                         "application/atom+xml": f"/{language}/feed/atom.xml"})
                for address in found.values():
                    self.assertTrue(page.xpath(f"//footer//a[@href='{address}']"))
