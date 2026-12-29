"""The reading view is offered where people read, and changes nothing elsewhere."""
from django.test import TestCase
from django.urls import reverse
from lxml import html

from glossary.models import GlossaryTerm
from studio.tests.helpers import (
    MODELS,
    make_content,
    make_people,
    make_published,
    public_url,
    signed_in,
)


class ReadingViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        make_people(cls)

    def page(self, path, client=None):
        response = (client or self.client).get(path)
        self.assertEqual(response.status_code, 200, path)
        return html.fromstring(response.content.decode())

    def assertOffered(self, page):
        (view,) = page.xpath("//*[@data-reading-view]")
        self.assertTrue(view.xpath("descendant-or-self::*[contains(@class, 'prose')]"))
        (group,) = page.xpath("//*[@role='radiogroup']")
        self.assertEqual(group.xpath(".//input[@type='radio']/@value"), ["compact", "standard", "spacious"])
        self.assertEqual(group.xpath(".//input[@checked]/@value"), ["standard"])
        self.assertEqual(len(page.xpath(f"//*[@id='{group.get('aria-labelledby')}']")), 1)
        return [label.text_content().strip() for label in group.xpath(".//label")]

    def test_guides_examples_and_history_offer_it_in_both_languages(self):
        paths = {"en": ["/en/ai-history/"], "de": ["/de/ai-history/"]}
        for key in ("guides", "usecases"):
            obj = make_published(key, self.author, self.editor, languages=("en", "de"))
            for language, known in paths.items():
                known.append(public_url(obj, language))
        for language, words in (("en", ["Compact", "Standard", "Spacious"]), ("de", ["Kompakt", "Standard", "Luftig"])):
            for path in paths[language]:
                with self.subTest(path=path):
                    self.assertEqual(self.assertOffered(self.page(path)), words)

    def test_a_page_without_running_text_has_no_switch(self):
        short = GlossaryTerm.objects.create(term="Short", slug="short", language="en", short_definition="Brief.")
        long = GlossaryTerm.objects.create(term="Long", slug="long", language="en", short_definition="Brief.",
                                           long_definition="<p>More to read.</p>")
        self.assertOffered(self.page(reverse("glossary:detail", args=[long.slug])))
        prompt = public_url(make_published("prompts", self.author, self.editor))
        for path in (reverse("glossary:detail", args=[short.slug]), prompt):
            self.assertFalse(self.page(path).xpath("//*[@role='radiogroup']"), path)

    def test_lists_forms_the_prompt_studio_and_previews_are_left_alone(self):
        author = signed_in(self.author)
        paths = ["/en/", "/en/guides/", "/en/prompt-studio/", "/en/newsletter/", "/en/search/", "/en/studio/"]
        for key in MODELS:
            obj = make_content(key, self.author)
            paths.append(reverse("studio:content_preview", args=[key, obj.pk, "en"]))
            paths.append(reverse("studio:content_edit", args=[key, obj.pk]))
        for path in paths:
            with self.subTest(path=path):
                page = self.page(path, author)
                self.assertFalse(page.xpath("//*[@data-reading-view or contains(@class, 'reading-switch')]"))

    def test_the_legal_pages_name_what_is_stored(self):
        for name in ("legal:privacy", "legal:cookies"):
            self.assertContains(self.client.get(reverse(name)), "mentoroai-reading")
