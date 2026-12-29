"""Links to the glossary bring the short definition with them."""
import json
import uuid

from django.conf import settings
from django.template import Context, Template
from django.test import TestCase
from django.utils import translation
from django.utils.safestring import mark_safe
from lxml import html

from glossary.models import GlossaryTerm
from glossary.templatetags.glossary_terms import MAX_CHARS, explained_terms
from studio.tests.helpers import (
    MODELS,
    make_people,
    make_published,
    make_tool,
    public_url,
)


def make_term(slug, definition="Short.", language="en", **extra):
    return GlossaryTerm.objects.create(term=extra.pop("term", slug.title()), slug=slug, language=language, short_definition=definition, **extra)


def link(path, text="x"):
    return f'<p><a href="{path}">{text}</a></p>'


class ExplainedTermsTests(TestCase):
    def setUp(self):
        translation.activate("en")
        self.addCleanup(translation.activate, settings.LANGUAGE_CODE)

    def rendered(self, content):
        return Template("{% load glossary_terms %}{% explain_terms %}{{ text }}{% endexplain_terms %}").render(
            Context({"text": mark_safe(content)}))

    def test_every_way_to_write_the_address_is_found(self):
        make_term("token", "Smallest unit.")
        for path in ("/en/glossary/token/", "/en/glossary/token/#more", "/en/glossary/token/?a=1", f"{settings.SITE_URL}/en/glossary/token/"):
            self.assertEqual(explained_terms(link(path)), {"/en/glossary/token/": {
                "term": "Token", "text": "Smallest unit.", "url": "/en/glossary/token/", "lang": "en"}}, path)

    def test_other_addresses_cost_no_query(self):
        make_term("token")
        with self.assertNumQueries(0):
            for path in ("https://example.com/en/glossary/token/", "/en/glossary/", "/en/guides/token/", "/fr/glossary/token/"):
                self.assertEqual(explained_terms(link(path)), {}, path)
            self.assertEqual(self.rendered("<p>/en/glossary/token/</p>"), "<p>/en/glossary/token/</p>")

    def test_the_number_of_terms_does_not_change_the_number_of_queries(self):
        text = ""
        for number in range(12):
            group = uuid.uuid4()
            make_term(f"term-{number}", translation_group=group)
            make_term(f"wort-{number}", "Kurz.", "de", translation_group=group)
            text += link(f"/en/glossary/term-{number}/") + link(f"/de/glossary/wort-{number}/")
        with self.assertNumQueries(2):
            self.assertEqual(len(explained_terms(text)), 24)

    def test_the_language_of_the_page_counts(self):
        group = uuid.uuid4()
        make_term("token", "English.", translation_group=group)
        make_term("zeichen", "Deutsch.", "de", translation_group=group)
        make_term("bias", "English only.")
        with translation.override("de"):
            terms = explained_terms(link("/en/glossary/token/") + link("/en/glossary/bias/"))
        self.assertEqual(terms["/en/glossary/token/"], {"term": "Zeichen", "text": "Deutsch.", "url": "/de/glossary/zeichen/", "lang": "de"})
        self.assertEqual((terms["/en/glossary/bias/"]["lang"], terms["/en/glossary/bias/"]["url"]), ("en", "/en/glossary/bias/"))

    def test_a_missing_term_or_definition_leaves_the_text_as_it_was(self):
        make_term("empty", "<p> </p>")
        text = link("/en/glossary/gone/") + link("/en/glossary/empty/")
        self.assertEqual(self.rendered(text), text)

    def test_definitions_are_text_and_cannot_leave_their_place(self):
        make_term("bad", '</script><script>alert(1)</script><b onclick="x()">Bold</b> &lt;img src=x onerror=alert(1)&gt;', term="<img src=x>A&B")
        page = self.rendered(link("/en/glossary/bad/"))
        self.assertEqual(page.count("<script"), 1)
        self.assertNotIn("onclick", page)
        self.assertNotIn("<img", page)
        (data,) = html.fromstring(page).xpath("//script[@type='application/json']/text()")
        # Plain text; the page shows it with textContent.
        self.assertEqual(json.loads(data)["/en/glossary/bad/"]["text"], "alert(1)Bold <img src=x onerror=alert(1)>")

    def test_a_long_definition_ends_at_a_word(self):
        make_term("long", "Several words. " * 200)
        text = explained_terms(link("/en/glossary/long/"))["/en/glossary/long/"]["text"]
        self.assertLessEqual(len(text), MAX_CHARS + 3)
        self.assertTrue(text.endswith("..."))


class ExplainedTermsOnPagesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        make_people(cls)

    def terms(self, path):
        response = self.client.get(path)
        self.assertEqual(response.status_code, 200)
        found = html.fromstring(response.content.decode()).xpath("//script[@id='explained-terms']/text()")
        return json.loads(found[0]) if found else {}

    def test_every_kind_of_text_explains_its_terms_as_they_are_now(self):
        term = make_term("token", "First.")
        other = make_term("other", "Other.", long_definition=link("/en/glossary/token/"))
        tool = make_tool()
        tool.set_current_language("en")
        tool.long_description = link("/en/glossary/token/")
        tool.save()
        paths = [other.get_absolute_url(), f"/en/catalog/{tool.slug}/"]
        for key in MODELS:
            obj = make_published(key, self.author, self.editor)
            field = "outro" if key == "prompts" else "body"
            live = {**obj.live_i18n, "en": {**obj.live_i18n["en"], field: link("/en/glossary/token/")}}
            type(obj)._default_manager.filter(pk=obj.pk).update(live_i18n=live)
            paths.append(public_url(obj))
        for definition in ("First.", "Corrected."):
            GlossaryTerm.objects.filter(pk=term.pk).update(short_definition=definition)
            for path in paths:
                with self.subTest(path=path, definition=definition):
                    self.assertEqual(self.terms(path)["/en/glossary/token/"]["text"], definition)
        term.delete()
        for path in paths:
            self.assertEqual(self.terms(path), {}, path)
