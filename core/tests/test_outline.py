"""The outline of long texts: anchors at render time, nothing else changed."""
from __future__ import annotations

import re
from types import SimpleNamespace

from django.template import Context, Template
from django.test import SimpleTestCase

from core.richtext import render_content
from core.richtext.outline import build_outline

BODY = "<h2>First steps</h2><p>One</p><h2>Prices &amp; plans</h2><p>Two</p><h2>First steps</h2><p>Three</p>"


def sections(*titles):
    return [SimpleNamespace(title=title) for title in titles]


class OutlineTests(SimpleTestCase):
    def test_every_entry_has_exactly_one_target(self):
        outline = build_outline(BODY, sections("Next", "First steps"))
        anchors = [anchor for anchor, _text in outline["entries"]]
        self.assertEqual(len(anchors), len(set(anchors)))
        in_body = re.findall(r'<h2 id="([^"]+)"', outline["body"])
        self.assertEqual(anchors, in_body + [entry["anchor"] for entry in outline["sections"]])

    def test_entries_are_plain_text(self):
        self.assertIn("Prices & plans", [text for _anchor, text in build_outline(BODY)["entries"]])
        rendered = Template(
            '{% load outline %}{% outline body as text %}{% for a, t in text.entries %}{{ t }}|{% endfor %}'
        ).render(Context({"body": BODY.replace("First steps", "&lt;script&gt;x&lt;/script&gt;")}))
        self.assertNotIn("<script>", rendered)

    def test_only_ids_are_added(self):
        without_ids = re.sub(r'(<h2) id="[^"]+"', r"\1", build_outline(BODY)["body"])
        self.assertEqual(without_ids, render_content(BODY))

    def test_a_short_text_stays_as_it_is(self):
        body = "<h2>Only one</h2><p>Text</p>"
        outline = build_outline(body, sections("Two"))
        self.assertEqual(outline["entries"], [])
        self.assertEqual(outline["body"], render_content(body))

    def test_the_text_is_still_sanitized(self):
        outline = build_outline(BODY + '<script>alert(1)</script><h2 onclick="x()">Four</h2>')
        self.assertNotIn("<script", outline["body"])
        self.assertNotIn("onclick", outline["body"])

    def test_anchors_avoid_the_ids_of_the_page_frame(self):
        outline = build_outline("<h2>Main content</h2><h2>B</h2><h2>C</h2>")
        self.assertNotIn("main-content", [anchor for anchor, _text in outline["entries"]])

    def test_titles_without_latin_letters_and_empty_headings(self):
        outline = build_outline("<h2>你好</h2><h2></h2><h2>B</h2><h2>C</h2>")
        self.assertEqual([text for _anchor, text in outline["entries"]], ["你好", "B", "C"])
        self.assertTrue(all(anchor for anchor, _text in outline["entries"]))
