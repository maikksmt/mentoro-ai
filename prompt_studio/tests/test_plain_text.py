from django.test import SimpleTestCase

from prompt_studio.plain_text import prompt_text


class PromptTextTests(SimpleTestCase):
    def check(self, *cases):
        for markup, text in cases:
            with self.subTest(markup=markup):
                self.assertEqual(prompt_text(markup), text)

    def test_blocks(self):
        self.check(
            ("", ""),
            ("<p>One</p><p>Two</p>", "One\n\nTwo"),
            ("<p>One<br>Two</p>", "One\nTwo"),
            ("<h2>Task</h2><p>Write.</p>", "## Task\n\nWrite."),
            ("<blockquote><p>One</p><p>Two</p></blockquote><p>After</p>", "> One\n\n> Two\n\nAfter"),
        )

    def test_lists(self):
        self.check(
            ("<ul><li>One</li><li>Two</li></ul><p>After</p>", "- One\n- Two\n\nAfter"),
            ("<ol><li>One</li><li>Two</li></ol>", "1. One\n2. Two"),
            ("<ul><li>One<ul><li>Inner</li></ul></li><li>Two</li></ul>", "- One\n   - Inner\n- Two"),
            ("<ul><li><p>One</p></li><li><p>Two</p></li></ul>", "- One\n- Two"),
        )

    def test_code_keeps_every_space(self):
        self.check(
            ("<pre><code>def f():\n    return  1\n</code></pre>", "def f():\n    return  1"),
            ("<p>Run <code>npm test</code> now.</p>", "Run `npm test` now."),
        )

    def test_inline_marks_links_and_tables(self):
        self.check(
            ("<p><strong>Bold </strong>text</p>", "**Bold** text"),
            ('<p><a href="https://example.com/a">Docs</a></p>', "Docs (https://example.com/a)"),
            ("<table><tr><th>A</th><th>B</th></tr><tr><td>1</td><td>2</td></tr></table>",
             "| A | B |\n| --- | --- |\n| 1 | 2 |"),
        )

    def test_special_characters_and_placeholders_survive(self):
        self.check(
            ("<p>{{ name }} &lt;b&gt; &amp; „Straße“ 🎨 [TOPIC]</p>", "{{ name }} <b> & „Straße“ 🎨 [TOPIC]"),
        )

    def test_no_markup_is_left(self):
        text = prompt_text('<p onclick="x()">A</p><script>alert(1)</script><img src="x" onerror="y()">')
        self.assertNotRegex(text, r"<|onclick|onerror")
