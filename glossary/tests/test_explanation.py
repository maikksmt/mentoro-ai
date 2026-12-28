from django.test import SimpleTestCase

from glossary.explanation import (
    explanation_html,
    readable_entities,
    same_content,
    with_paragraphs,
)

#: How explanations were stored before the editor, and what visitors get.
OLDER_TEXTS = {
    "one sentence": ("Ein Satz.", "<p>Ein Satz.</p>"),
    "line breaks": ("Eins\nZwei\n\nDrei", "<p>Eins<br>Zwei</p>\n<p>Drei</p>"),
    "Windows line breaks": ("Eins\r\n\r\nZwei", "<p>Eins</p>\n<p>Zwei</p>"),
    "sentence and list": (
        "<strong>Token</strong> sind Teile.\n<ul>\n<li>Eins</li>\n</ul>",
        "<p><strong>Token</strong> sind Teile.</p>\n<ul>\n<li>Eins</li>\n</ul>",
    ),
    "list and sentence": ("<ul><li>Eins</li></ul>Danach", "<ul><li>Eins</li></ul>\n<p>Danach</p>"),
    "link and signs": (
        'A &amp; B &lt; <a href="https://example.org/">hier</a>', None,
    ),
}


class ExplanationTests(SimpleTestCase):
    def test_older_texts(self):
        for name, (stored, shown) in OLDER_TEXTS.items():
            with self.subTest(name):
                html = explanation_html(stored)
                if shown:
                    self.assertHTMLEqual(html, shown)
                self.assertNotIn("<p><ul", html)
                self.assertNotIn("<p></p>", html)

    def test_complete_html_is_not_touched(self):
        for html in (
            "", "<p>Eins</p>\n<p>Zwei</p>", "<h2>T</h2><ul><li>a<ul><li>b</li></ul></li></ul>",
            '<pre class="language-python"><code>a = 1\n\nb = 2</code></pre>',
            "<table><tbody><tr><td>1</td></tr></tbody></table>", "<blockquote><p>Zitat</p></blockquote>",
        ):
            with self.subTest(html=html):
                self.assertEqual(with_paragraphs(html), html)

    def test_doing_it_twice_changes_nothing(self):
        for stored, _shown in OLDER_TEXTS.values():
            once = with_paragraphs(stored)
            self.assertEqual(with_paragraphs(once), once)

    def test_nothing_unsafe_reaches_visitors(self):
        for attack in (
            "<script>alert(1)</script>", '<img src="x" onerror="alert(1)">', '<a href="javascript:alert(1)">x</a>',
            '<p onclick="alert(1)">x</p>', "<svg/onload=alert(1)>", '<iframe srcdoc="<script>alert(1)</script>"></iframe>',
            '<p style="background:url(javascript:alert(1))">x</p>', "<scr<script>ipt>alert(1)</script>",
        ):
            for text in (attack, f"Text {attack}\n\n<ul><li>{attack}</li></ul>"):
                with self.subTest(text=text):
                    html = explanation_html(text).lower()
                    for trace in ("<script", "<svg", "href=\"javascript", " srcdoc", "url(javascript"):
                        self.assertNotIn(trace, html)
                    self.assertNotRegex(html, r"<[^>]+\son\w+=")

    def test_umlauts_are_stored_as_letters(self):
        self.assertEqual(readable_entities("&Uuml;ber &lt;b&gt; &amp;uuml; &nbsp;&unknown;"), "Über &lt;b&gt; &amp;uuml; &nbsp;&unknown;")

    def test_same_content(self):
        self.assertTrue(same_content("<p>&Uuml;ber <b>uns</b></p>\n<ul>\n<li>a</li></ul>", "<p>Über  <strong>uns</strong></p><ul><li>a</li>\n</ul>"))
        for other in ("<p>Unter uns</p>", "<p>Über <em>uns</em></p>", "<p>Über uns</p><p></p>"):
            self.assertFalse(same_content("<p>Über uns</p>", other))
        self.assertFalse(same_content("<pre>a\n  b</pre>", "<pre>a\n b</pre>"))
        self.assertFalse(same_content('<a href="/a">x</a>', '<a href="/b">x</a>'))
