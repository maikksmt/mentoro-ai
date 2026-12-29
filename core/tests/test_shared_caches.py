"""
What a cache shared by several people may keep.

Pages carry the visitor's own token and menus, so none of them is offered to a shared
cache, and the server keeps no finished page either. Publishing, changing and
withdrawing therefore show at once.
"""
from django.test import TestCase
from django.urls import reverse

from studio.tests.helpers import (
    ARCHIVE,
    MODELS,
    act,
    edit,
    fresh,
    make_content,
    make_people,
    make_published,
    public_url,
    signed_in,
)

LISTS = {"guides": "/en/guides/", "prompts": "/en/prompts/", "usecases": "/en/usecases/"}
#: The only answers that are the same for everyone and say so.
SHARED = ("/en/feed/rss.xml", "/de/feed/atom.xml", "/en/jsi18n/")


class SharedCacheTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        make_people(cls)

    def test_no_page_is_offered_to_a_shared_cache(self):
        obj = make_published("guides", self.author, self.editor)
        draft = make_content("guides", self.author)
        public = ["/en/", *LISTS.values(), public_url(obj), "/en/catalog/", "/en/glossary/", "/en/search/?q=First", "/en/prompt-studio/", "/en/newsletter/"]
        private = ["/en/account/dashboard/", "/en/studio/", reverse("studio:content_edit", args=["guides", draft.pk]),
                   reverse("studio:content_preview", args=["guides", draft.pk, "en"])]
        for client, paths in ((self.client, public), (signed_in(self.author), public + private)):
            for path in paths:
                with self.subTest(path=path, signed_in=client is not self.client):
                    response = client.get(path)
                    self.assertEqual(response.status_code, 200)
                    control = response.get("Cache-Control", "")
                    self.assertNotIn("public", control)
                    self.assertNotIn("s-maxage", control)
                    self.assertIn("Cookie", response.get("Vary", ""))
                    if "/studio/" in path and "prompt-studio" not in path:
                        self.assertIn("no-store", control)

    def test_what_is_shared_names_no_one(self):
        make_published("guides", self.author, self.editor, languages=("en", "de"))
        client = signed_in(self.author)
        for path in SHARED:
            with self.subTest(path=path):
                own, visitor = client.get(path), self.client.get(path)
                self.assertIn("public", visitor["Cache-Control"])
                self.assertEqual(own.content, visitor.content)
                self.assertFalse(visitor.cookies)

    def test_publishing_changing_and_withdrawing_show_at_once(self):
        for key in MODELS:
            with self.subTest(type=key):
                path = LISTS[key]
                self.assertNotContains(self.client.get(path), f"Zebra {key}")
                obj = make_published(key, self.author, self.editor, title=f"Zebra {key}")
                address = public_url(obj)
                for page in (path, address):
                    self.assertContains(self.client.get(page), f"Zebra {key}")
                edit(signed_in(self.author), obj, title=f"Okapi {key}")
                for page in (path, address):
                    self.assertNotContains(self.client.get(page), f"Okapi {key}")
                act(fresh(obj), ("submit_for_review", self.author), ("approve", self.editor), ("publish", self.author))
                for page in (path, address):
                    self.assertContains(self.client.get(page), f"Okapi {key}")
                act(fresh(obj), (ARCHIVE, self.author))
                self.assertNotContains(self.client.get(path), f"Okapi {key}")
                self.assertEqual(self.client.get(address).status_code, 404)
