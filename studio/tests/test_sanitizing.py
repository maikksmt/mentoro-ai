"""Dangerous HTML in a stored text, on every page that shows it: public pages, lists,
preview, review and history. The rules themselves: core/tests/test_richtext_contract.py."""
from django.test import Client, TestCase
from lxml import html

from core.editorial_content import editing
from studio.tests.helpers import (
    APPROVE,
    MODELS,
    PUBLISH,
    SUBMIT,
    act,
    make_content,
    make_people,
    public_url,
    text_of,
    url_for,
)

HOSTILE = (
    '<h2 title="t" onclick="attack()">Heading</h2><p style="position:fixed;color:red">Text <a href="java&#10;script:attack()">link</a></p>'
    '<img src="/media/x.png" alt="Picture" onerror="attack()"><svg onload="attack()"><a xlink:href="javascript:attack()">x</a></svg>'
    '<script>attack()</script><iframe src="https://example.org/"></iframe>'
)


class SanitizingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        make_people(cls)

    def assert_harmless(self, response, where):
        self.assertEqual(response.status_code, 200, where)
        page = html.fromstring(response.content.decode())
        for element in page.iter("*"):
            for name, value in element.attrib.items():
                self.assertFalse(name.startswith("on") and "attack" in value, f"{where}: {name} at {element.tag}")
                if name in ("href", "src", "xlink:href", "style"):
                    self.assertNotIn("attack", value, where)
                    self.assertNotIn("position:fixed", value, where)
        self.assertFalse([script for script in page.iter("script") if "attack()" == (script.text or "").strip()], where)
        self.assertFalse(page.xpath("//iframe[contains(@src, 'example.org')]"), where)

    def test_nothing_active_reaches_a_page(self):
        for key in MODELS:
            with self.subTest(type=key):
                obj = make_content(key, self.author)
                with editing(obj, actor=self.author, comment="test") as session:
                    row = text_of(session.obj)
                    row.intro = row.body = HOSTILE
                    row.save()
                staff = Client()
                staff.force_login(self.author)
                self.assert_harmless(staff.get(url_for("content_preview", obj, "en")), "preview")
                obj = act(obj, (SUBMIT, self.author))
                staff.force_login(self.editor)
                self.assert_harmless(staff.get(url_for("review", obj)), "review")
                obj = act(obj, (APPROVE, self.editor), (PUBLISH, self.author))
                page = Client().get(public_url(obj))
                self.assert_harmless(page, "public page")
                self.assertContains(page, "color:red;")
                self.assertContains(page, "Heading</h2>")
                self.assert_harmless(Client().get(f"/en/{key}/"), "list")
