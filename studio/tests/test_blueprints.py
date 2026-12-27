"""The library of layout blocks: complete, translated, safe to store, offered
where it makes sense - and its example texts never reach visitors."""
from __future__ import annotations

import re
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.contrib.staticfiles import finders
from django.template.loader import render_to_string
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import translation
from lxml import html

from core.editorial_workflow import Refusal, WorkflowRefused
from core.richtext import render_content
from core.richtext.blueprints import (
    BLUEPRINTS,
    CATEGORIES,
    blueprint_html,
    count_placeholders,
    placeholder_texts,
    undescribed_images,
)
from studio.tests.helpers import (
    APPROVE,
    MODELS,
    PUBLISH,
    SUBMIT,
    act,
    edit,
    form_data,
    fresh,
    make_content,
    make_people,
    make_published,
    make_submitted,
    make_tool,
    press,
    public_url,
    signed_in,
    text_of,
    url_for,
)

KEYS = [blueprint.key for blueprint in BLUEPRINTS]
LANGUAGES = [code for code, _name in settings.LANGUAGES]
CARDS = blueprint_html("cards_3col", "en")
IMAGE_KEYS = [key for key in KEYS if "<img" in blueprint_html(key, "en")]
#: What the image dialog of the editor stores for "Image is decorative".
DECORATIVE = 'alt="" role="presentation"'


def finished(markup: str) -> str:
    """A blueprint after the author wrote a text of their own everywhere."""
    page = html.fragment_fromstring(markup)
    for element in page.iter():
        for name in ("text", "tail"):
            if " ".join((getattr(element, name) or "").split()) in placeholder_texts():
                setattr(element, name, "Written by the author")
        if element.tag == "img":
            element.set("src", "/media/images/own.png")
            element.set("alt", "Own picture")
    return html.tostring(page, encoding="unicode")


class LibraryTests(SimpleTestCase):
    def test_every_layout_is_in_the_library_once(self):
        folder = Path(settings.BASE_DIR) / "templates/content/richtext_snippets"
        self.assertEqual(sorted(KEYS), sorted(path.stem for path in folder.glob("*.html")))
        self.assertEqual(len(KEYS), 17)
        self.assertEqual({blueprint.category for blueprint in BLUEPRINTS}, set(CATEGORIES))
        for language in LANGUAGES:
            with translation.override(language):
                self.assertEqual(len({str(blueprint.name) for blueprint in BLUEPRINTS}), 17)

    def test_the_sanitizer_removes_nothing(self):
        for key in KEYS:
            with self.subTest(key), translation.override("en"):
                raw = html.fragment_fromstring(render_to_string(f"content/richtext_snippets/{key}.html").strip())
                stored = html.fragment_fromstring(render_content(blueprint_html(key, "en")))
                self.assertEqual(
                    [(element.tag, dict(element.attrib)) for element in raw.iter()],
                    [(element.tag, dict(element.attrib)) for element in stored.iter()],
                )

    def test_example_texts_are_written_in_the_language_of_the_content(self):
        for key in KEYS:
            with self.subTest(key):
                english, german = (
                    {" ".join(text.split()) for text in html.fragment_fromstring(blueprint_html(key, code)).itertext()}
                    for code in ("en", "de")
                )
                shared = {text for text in english & german if len(text) > 3}
                self.assertEqual(shared, set())

    def test_the_interface_language_does_not_matter(self):
        with translation.override("de"):
            self.assertIn("Heading of card 1", blueprint_html("cards_3col", "en"))

    def test_no_headings_that_would_disturb_the_outline(self):
        for key in KEYS:
            self.assertNotRegex(blueprint_html(key, "en"), r"<h[1-6]")

    def test_the_stylesheet_has_all_classes(self):
        css = Path(finders.find("css/output.css")).read_text(encoding="utf-8")
        used = {name for key in KEYS for names in re.findall(r'class="([^"]*)"', blueprint_html(key, "en")) for name in names.split()}
        # Published pages may contain blocks copied from the former examples.
        used |= {"md:flex", "md:items-center", "md:w-1/3", "md:w-2/3", "md:grid-cols-2", "md:grid-cols-3",
                 "md:grid-cols-4", "max-h-32", "max-h-56", "my-4", "border-accent", "text-accent", "text-primary"}
        for name in sorted(used - {"not-prose"}):
            self.assertIn("." + re.sub(r"([^\w-])", r"\\\1", name), css, name)


class PlaceholderTests(SimpleTestCase):
    def test_every_new_block_needs_work_and_none_afterwards(self):
        for key in KEYS:
            for language in LANGUAGES:
                with self.subTest(key=key, language=language):
                    self.assertGreater(count_placeholders(blueprint_html(key, language)), 0)
                    self.assertEqual(count_placeholders(finished(blueprint_html(key, language))), 0)

    def test_what_counts(self):
        text = "The one sentence readers should remember."
        for number, markup in (
            (1, f"<p>{text}</p>"),
            (1, f"<p><strong>{text}</strong></p>"),
            (1, "<p>The one <em>sentence</em> readers\n should&nbsp;remember.</p>"),
            (0, f"<p>{text} And one more.</p>"),
            (0, "<p>Tip</p><p>Key takeaway</p><p>Achtung</p><p>\u2139\ufe0f</p>"),
            (0, ""),
            (0, None),
            (2, '<img src="/static/img/example.svg" alt="Describe what the image shows">'),
            (1, '<img src="https://cdn.test/static/img/example.0a1b2c.svg" alt="A cat">'),
            (1, '<img src="/media/cat.png" alt="Beschreiben Sie, was das Bild zeigt">'),
            (1, '<img src="/media/cat.png" alt="Beschreibe, was das Bild zeigt">'),
            (0, '<img src="/media/img/example-chart.svg" alt="">'),
        ):
            with self.subTest(markup=markup):
                self.assertEqual(count_placeholders(markup), number)


class ImageDescriptionTests(SimpleTestCase):
    def test_what_counts(self):
        for number, markup in (
            (1, '<img src="/media/a.png">'),
            (1, '<img src="/media/a.png" alt="">'),
            (1, '<img src="/media/a.png" alt>'),
            (1, '<img src="/media/a.png" alt=" &nbsp;\n">'),
            (1, '<img src="/media/a.png" alt="" title="A title is no description">'),
            (1, '<figure><img src="/media/a.png" alt=""><figcaption>Neither is a caption</figcaption></figure>'),
            (1, '<img src="/media/a.png" alt="" role="img">'),
            (2, '<img src="/media/a.png" alt=""><img src="/media/b.png" alt="A cat"><img src="/media/a.png">'),
            (0, '<img src="/media/a.png" alt="A cat">'),
            (0, f'<img src="/media/a.png" {DECORATIVE}>'),
            (0, '<IMG SRC="/media/a.png" ALT="" ROLE="None">'),
            (0, "<p>&lt;img src=x&gt; is how images are written</p>"),
            (0, ""),
            (0, None),
        ):
            with self.subTest(markup=markup):
                self.assertEqual(len(undescribed_images(markup)), number)

    def test_an_emptied_example_is_not_a_finished_block(self):
        self.assertEqual(len(IMAGE_KEYS), 3)
        for key in IMAGE_KEYS:
            for language in LANGUAGES:
                with self.subTest(key=key, language=language):
                    done = finished(blueprint_html(key, language))
                    self.assertEqual(undescribed_images(done), [])
                    emptied = done.replace('alt="Own picture"', 'alt=""')
                    self.assertEqual(count_placeholders(emptied), 0)
                    self.assertEqual(undescribed_images(emptied), ["/media/images/own.png"])

    def test_visitors_get_an_empty_alt_for_a_decorative_image(self):
        self.assertHTMLEqual(render_content(f'<img src="/a.png" {DECORATIVE}>'), '<img src="/a.png" alt="">')


class PickerTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        make_people(cls)

    def test_the_dialog_offers_everything_in_the_language_of_the_content(self):
        client = signed_in(self.author)
        for language, text in (("en", "Heading of card 1"), ("de", "Überschrift der Karte 1")):
            response = client.get(reverse("studio:blueprint_picker"), {"content": language})
            page = html.fromstring(response.content.decode())
            self.assertEqual(page.xpath("//@data-blueprint"), KEYS)
            self.assertEqual(len(page.xpath("//*[@data-blueprint-html]")), 17)
            self.assertIn(text, response.content.decode())

    def test_who_may_open_it(self):
        url = reverse("studio:blueprint_picker") + "?content=en"
        self.assertEqual(self.client.get(url).status_code, 302)
        for person, status in ((self.plain, 403), (self.staff, 403), (self.editor, 200), (self.admin, 200)):
            self.assertEqual(signed_in(person).get(url).status_code, status)
        self.assertEqual(signed_in(self.author).get(reverse("studio:blueprint_picker") + "?content=xx").status_code, 404)

    def test_the_guide_page_shows_all_of_them_without_html_to_copy(self):
        response = signed_in(self.author).get(reverse("studio:layout_examples"))
        page = html.fromstring(response.content.decode())
        self.assertCountEqual(page.xpath("//article/h3/@id"), KEYS)
        self.assertEqual(page.xpath("//main//textarea"), [])

    def test_fields_with_and_without_the_button(self):
        client, admin = signed_in(self.author), signed_in(self.admin)
        def name(field):
            return field.get("name").rpartition("-")[2]

        offered, missing = {}, {}
        pages = {key: client.get(reverse("studio:content_new", args=(key,))) for key in MODELS}
        pages["tools"] = admin.get(reverse("studio:tools_new"))
        for key, response in pages.items():
            page = html.fromstring(response.content.decode())
            fields = page.xpath("//textarea[@data-richtext]")
            offered[key] = {name(field) for field in fields if field.get("data-blueprints") is not None}
            missing[key] = {name(field) for field in fields} - offered[key]
        self.assertEqual(offered, {
            "guides": {"intro", "body"}, "prompts": {"intro", "outro"}, "usecases": {"intro", "body", "outro"},
            "comparisons": {"intro", "body", "summary", "pros", "cons", "special"}, "tools": {"long_description"},
        })
        self.assertEqual(missing, {
            "guides": {"teaser"}, "prompts": {"body"}, "usecases": set(), "comparisons": set(),
            "tools": {"short_description"},
        })


class WorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        make_people(cls)

    def refusal(self, obj, action, person):
        with self.assertRaises(WorkflowRefused) as caught:
            act(obj, (action, person))
        return caught.exception.reason

    def test_a_draft_with_examples_can_be_saved_but_not_submitted(self):
        client = signed_in(self.author)
        for key in MODELS:
            with self.subTest(key):
                obj = make_content(key, self.author)
                edit(client, obj, intro=CARDS)
                self.assertHTMLEqual(text_of(obj).intro, CARDS)
                page = press(client, obj, SUBMIT) and client.get(url_for("content_edit", obj))
                self.assertContains(page, 'id="placeholder-places"')
                self.assertContains(page, "English: Introduction (6)")
                self.assertContains(page, "Example texts or images from a blueprint")
                self.assertEqual(fresh(obj).status, "draft")
                edit(client, obj, intro=finished(CARDS))
                self.assertNotContains(client.get(url_for("content_edit", obj)), 'id="placeholder-places"')
                press(client, obj, SUBMIT)
                self.assertEqual(fresh(obj).status, "review")

    def test_nested_rows_and_other_languages_count_too(self):
        guide = make_content("guides", self.author, languages=("en", "de"))
        section = guide.sections.first()
        section.translations.filter(language_code="de").update(body=blueprint_html("callout_tip", "de"))
        self.assertEqual(self.refusal(guide, SUBMIT, self.author), Refusal.PLACEHOLDERS)
        page = signed_in(self.author).get(url_for("content_edit", guide) + "?content=en")
        self.assertContains(page, "German: Section 1 · Main text (1)")

        comparison = make_content("comparisons", self.author)
        comparison.tool_entries.first().translations.update(pros=blueprint_html("checklist", "en"))
        self.assertEqual(self.refusal(comparison, SUBMIT, self.author), Refusal.PLACEHOLDERS)

    def test_approval_and_publication_check_again(self):
        """For content that got past the first check, such as a version
        submitted before it existed."""
        for key in MODELS:
            with self.subTest(key):
                obj = make_submitted(key, self.author)
                with mock.patch("core.editorial_workflow.has_placeholders", return_value=True):
                    self.assertEqual(self.refusal(obj, APPROVE, self.editor), Refusal.PLACEHOLDERS)
                obj = act(obj, (APPROVE, self.editor))
                with mock.patch("core.editorial_workflow.has_placeholders", return_value=True):
                    self.assertEqual(self.refusal(obj, PUBLISH, self.author), Refusal.PLACEHOLDERS)

    def test_an_image_block_without_description_stays_a_draft(self):
        client = signed_in(self.author)
        field = {"prompts": "outro"}
        for key, blueprint in zip(MODELS, IMAGE_KEYS + IMAGE_KEYS[:1], strict=True):
            with self.subTest(key):
                name = field.get(key, "body")
                block = finished(blueprint_html(blueprint, "en"))
                obj = make_content(key, self.author)
                for left in (' alt=""', ' alt="  "', ""):
                    edit(client, obj, **{name: block.replace(' alt="Own picture"', left)})
                    self.assertEqual(self.refusal(obj, SUBMIT, self.author), Refusal.IMAGE_DESCRIPTION)
                page = press(client, obj, SUBMIT) and client.get(url_for("content_edit", obj))
                self.assertContains(page, "An image has no description")
                self.assertContains(page, 'id="image-places"')
                self.assertNotContains(page, 'id="placeholder-places"')
                self.assertEqual(fresh(obj).status, "draft")

                edit(client, obj, **{name: block})
                self.assertNotContains(client.get(url_for("content_edit", obj)), 'id="image-places"')
                press(client, obj, SUBMIT)
                self.assertEqual(fresh(obj).status, "review")

    def test_a_decorative_image_goes_all_the_way(self):
        client = signed_in(self.author)
        block = finished(blueprint_html(IMAGE_KEYS[0], "en")).replace('alt="Own picture"', DECORATIVE)
        obj = make_content("guides", self.author)
        edit(client, obj, body=block)
        self.assertIn('role="presentation"', text_of(obj).body)
        obj = act(obj, (SUBMIT, self.author), (APPROVE, self.editor), (PUBLISH, self.author))
        page = html.fromstring(self.client.get(public_url(obj)).content.decode())
        self.assertEqual(page.xpath("//img[@src='/media/images/own.png']/@alt"), [""])

    def test_images_in_nested_rows_and_other_languages_count_too(self):
        guide = make_content("guides", self.author, languages=("en", "de"))
        guide.sections.first().translations.filter(language_code="de").update(body='<img src="/a.png" alt="">')
        self.assertEqual(self.refusal(guide, SUBMIT, self.author), Refusal.IMAGE_DESCRIPTION)
        page = signed_in(self.author).get(url_for("content_edit", guide) + "?content=en")
        self.assertContains(page, "German: Section 1 · Main text (1)")

        comparison = make_content("comparisons", self.author)
        comparison.tool_entries.first().translations.update(pros='<img src="/a.png">')
        self.assertEqual(self.refusal(comparison, SUBMIT, self.author), Refusal.IMAGE_DESCRIPTION)

        guide = make_content("guides", self.author, title="How <img src=x> works")
        self.assertEqual(act(guide, (SUBMIT, self.author)).status, "review")

    def test_approval_and_publication_check_descriptions_again(self):
        for key in MODELS:
            with self.subTest(key):
                obj = make_submitted(key, self.author)
                with mock.patch("core.editorial_workflow.has_undescribed_images", return_value=True):
                    self.assertEqual(self.refusal(obj, APPROVE, self.editor), Refusal.IMAGE_DESCRIPTION)
                obj = act(obj, (APPROVE, self.editor))
                with mock.patch("core.editorial_workflow.has_undescribed_images", return_value=True):
                    self.assertEqual(self.refusal(obj, PUBLISH, self.author), Refusal.IMAGE_DESCRIPTION)

    def test_what_was_published_before_the_check_stays_online(self):
        """Its next version has to describe the image, or say it is decorative."""
        client = signed_in(self.author)
        old = '<p>Old text</p><img src="/media/old.png" alt="">'
        obj = make_content("guides", self.author)
        edit(client, obj, body=old)
        with mock.patch("core.editorial_workflow.has_undescribed_images", return_value=False):
            obj = act(obj, (SUBMIT, self.author), (APPROVE, self.editor), (PUBLISH, self.author))
        before = self.visible(obj)
        self.assertIn("/media/old.png", before)

        self.assertContains(client.get(url_for("content_edit", obj)), 'id="image-places"')
        edit(client, obj, body=old.replace("Old text", "New text"))
        self.assertIn("New text", text_of(obj).body)
        self.assertEqual(self.refusal(obj, SUBMIT, self.author), Refusal.IMAGE_DESCRIPTION)
        self.assertEqual(self.visible(obj), before)

        edit(client, obj, body=old.replace("Old text", "New text").replace('alt=""', DECORATIVE))
        act(obj, (SUBMIT, self.author), (APPROVE, self.editor), (PUBLISH, self.author))
        self.assertIn("New text", self.visible(obj))

    def test_visitors_see_nothing_until_the_next_publication(self):
        client = signed_in(self.author)
        obj = make_published("guides", self.author, self.editor)
        before = self.visible(obj)
        edit(client, obj, body=CARDS)
        self.assertEqual(fresh(obj).status, "draft")
        self.assertEqual(self.visible(obj), before)

        edit(client, obj, body=finished(CARDS))
        act(obj, (SUBMIT, self.author), (APPROVE, self.editor), (PUBLISH, self.author))
        self.assertContains(self.client.get(public_url(obj)), "Written by the author")

    def visible(self, obj) -> str:
        page = html.fromstring(self.client.get(public_url(obj)).content.decode())
        return html.tostring(page.xpath("//main")[0], encoding="unicode")

    def test_the_same_block_in_preview_review_and_public_page(self):
        client = signed_in(self.author)
        everything = "".join(finished(blueprint_html(key, "en")) for key in KEYS)
        blocks = self.blocks(everything)
        self.assertEqual(len(blocks), 17)
        field = {"prompts": "outro"}
        for key in MODELS:
            with self.subTest(key):
                obj = make_content(key, self.author)
                edit(client, obj, **{field.get(key, "body"): everything})
                self.assertEqual(self.blocks(client.get(url_for("content_preview", obj, "en"))), blocks)
                obj = act(obj, (SUBMIT, self.author))
                self.assertEqual(self.blocks(signed_in(self.editor).get(url_for("review", obj))), blocks)
                obj = act(obj, (APPROVE, self.editor), (PUBLISH, self.author))
                self.assertEqual(self.blocks(self.client.get(public_url(obj))), blocks)

    def blocks(self, source) -> list[str]:
        page = html.fromstring(source if isinstance(source, str) else source.content.decode())
        found = page.xpath("//*[contains(concat(' ', @class, ' '), ' not-prose ')]")
        found = [block for block in found if "Written by the author" in block.text_content()]
        return [re.sub(r"\s+", " ", html.tostring(block, encoding="unicode", with_tail=False)) for block in found]

    def test_a_blueprint_changes_no_permission(self):
        obj = make_content("guides", self.author)
        for person in (self.other_author, self.editor):
            client = signed_in(person)
            self.assertEqual(client.get(url_for("content_edit", obj)).status_code, 404)
            self.assertEqual(client.post(url_for("content_edit", obj), {"text-body": CARDS}).status_code, 404)
        self.assertEqual(text_of(obj).body, "<p>Body en</p>")


class ToolTests(TestCase):
    """Tools have no review: what is saved is online."""

    @classmethod
    def setUpTestData(cls):
        make_people(cls)

    def test_examples_are_refused_when_saving(self):
        client, tool = signed_in(self.admin), make_tool()
        url = reverse("studio:tools_edit", args=(tool.pk,)) + "?content=en"
        page = client.get(url)
        data = form_data(page)
        (name,) = [name for name in data if name.endswith("long_description")]
        response = client.post(url, {**data, name: blueprint_html("infobox_tip", "en")})
        self.assertContains(response, "1 example from a blueprint is still in the text", status_code=response.status_code)
        self.assertNotIn("one step further", tool.translations.get(language_code="en").long_description or "")
        client.post(url, {**data, name: finished(blueprint_html("infobox_tip", "en"))})
        self.assertIn("Written by the author", tool.translations.get(language_code="en").long_description)
        self.assertContains(self.client.get(public_url(tool)), "Written by the author")

    def test_images_need_a_description_unless_they_were_online_without(self):
        client, tool = signed_in(self.admin), make_tool()

        def stored():
            return tool.translations.get(language_code="en").long_description

        url = reverse("studio:tools_edit", args=(tool.pk,)) + "?content=en"
        old, new = '<p>Old</p><img src="/media/old.png">', '<img src="/media/new.png" alt="">'
        tool.translations.filter(language_code="en").update(long_description=old)
        data = form_data(client.get(url))
        (name,) = [name for name in data if name.endswith("long_description")]

        client.post(url, {**data, name: old.replace("Old", "Changed")})
        self.assertIn("Changed", stored())
        data = form_data(client.get(url))
        response = client.post(url, {**data, name: old + new})
        self.assertContains(response, "1 image has no description", status_code=response.status_code)
        self.assertNotIn("new.png", stored())
        client.post(url, {**data, name: old + new.replace('alt=""', DECORATIVE)})
        self.assertIn("new.png", stored())
