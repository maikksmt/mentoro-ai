"""The outline of long texts: anchors at render time, nothing else changed."""
from __future__ import annotations

import re
from html import unescape
from types import SimpleNamespace

from django.template import Context, Template
from django.test import SimpleTestCase

from core.richtext import render_content
from core.richtext.outline import build_outline

BODY = "<h2>First steps</h2><p>One</p><h2>Prices &amp; plans</h2><p>Two</p><h2>First steps</h2><p>Three</p>"


def sections(*titles, body=""):
    return [SimpleNamespace(title=title, body=body) for title in titles]


def anchors_of(outline):
    return [anchor for anchor, _text in outline["entries"]]


def ids_in(html):
    return [unescape(value) for value in re.findall(r'<[a-z0-9]+[^>]*? id="([^"]*)"', html)]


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


class ExistingIdTests(SimpleTestCase):
    """Texts that already carry ids, wherever and however often."""

    def test_an_id_of_a_later_heading_is_not_taken_by_an_earlier_one(self):
        outline = build_outline('<h2>Prices</h2><h2 id="prices">Costs</h2><h2>End</h2>')
        self.assertEqual(anchors_of(outline), ["prices-2", "prices", "end"])

    def test_ids_of_other_elements_are_avoided(self):
        outline = build_outline('<h2>Prices</h2><p id="prices">x</p><h2>B</h2><h2>C</h2>')
        self.assertEqual(anchors_of(outline)[0], "prices-2")
        self.assertEqual(ids_in(outline["body"]).count("prices"), 1)

    def test_ids_in_the_other_texts_of_the_page_are_avoided(self):
        outline = build_outline(
            "<h2>Intro</h2><h2>Outro</h2><h2>Step</h2>",
            sections("Next", body='<p id="step">x</p><p id="next">y</p>'),
            before='<p id="intro">x</p>',
            after='<table id="outro"><tbody><tr><td>x</td></tr></tbody></table>',
        )
        self.assertEqual(anchors_of(outline), ["intro-2", "outro-2", "step-2", "next-2"])

    def test_a_working_id_is_kept_as_it_is(self):
        body = '<h2 id="Alte_Marke">One</h2><h2 id="über-uns">Two</h2><h2 id="a b">Three</h2>'
        outline = build_outline(body)
        self.assertEqual(anchors_of(outline), ["Alte_Marke", "über-uns", "a b"])
        self.assertEqual(outline["body"], render_content(body))

    def test_the_first_of_two_equal_ids_keeps_it(self):
        """A link to it leads to the first element, before and after."""
        outline = build_outline(
            '<h2 id="x">One</h2><h2 id="x" class="big">Two</h2><p id="y">p</p><h2 id="y">Three</h2>'
        )
        self.assertEqual(anchors_of(outline), ["x", "two", "three"])
        self.assertIn('<h2 id="two" class="big">Two</h2>', outline["body"])
        self.assertEqual(ids_in(outline["body"]), ["x", "two", "y", "three"])

    def test_a_short_text_loses_ids_that_are_taken_and_gets_no_new_ones(self):
        outline = build_outline('<h2 id="x">A</h2><h2 id="x">B</h2><h2></h2>')
        self.assertEqual(outline["entries"], [])
        self.assertEqual(ids_in(outline["body"]), ["x", "b"])
        self.assertNotIn("main-content", ids_in(build_outline('<h2 id="main-content">A</h2>')["body"]))

    def test_an_id_already_used_in_the_introduction_is_replaced(self):
        outline = build_outline('<h2 id="x">One</h2><h2>B</h2><h2>C</h2>', before='<p id="x">p</p>')
        self.assertEqual(anchors_of(outline)[0], "one")

    def test_an_id_the_page_needs_itself_is_replaced(self):
        outline = build_outline('<h2 id="toast-container">One</h2><h2>Top</h2><h2>C</h2>')
        self.assertEqual(anchors_of(outline), ["one", "top-2", "c"])

    def test_special_characters_survive_in_id_and_link(self):
        body = '<h2 id="a&amp;b%20c&quot;">One</h2><h2>B</h2><h2>C</h2>'
        outline = build_outline(body)
        self.assertEqual(anchors_of(outline)[0], 'a&b%20c"')
        html = Template('{% include "partials/_outline.html" %}').render(
            Context({"entries": outline["entries"]})
        )
        self.assertIn('href="#a%26b%2520c%22"', html)

    def test_text_that_only_looks_like_an_id_is_ignored(self):
        body = (
            """<h2 title="id='prices' &gt; x">One</h2><p>id="two"</p>"""
            "<h2>Prices</h2><h2>Two</h2>"
        )
        self.assertEqual(anchors_of(build_outline(body)), ["one", "prices", "two"])

    def test_line_breaks_do_not_shift_the_headings(self):
        body = "<p>ä\n\n</p>\n<h2\nclass='x'>One\nline</h2>\n<h2>B</h2>\r\n<h2>C</h2>"
        outline = build_outline(body)
        self.assertEqual([text for _anchor, text in outline["entries"]], ["One line", "B", "C"])
        self.assertEqual(re.sub(r' id="[^"]*"', "", outline["body"]), render_content(body))
