"""
The canonical rich-text contract and its renderer.

The expected values were captured from the filter before Beta 11.2, when bleach
did the work. They stayed the same when nh3 replaced it in December 2026, so the
suite is still a golden master: what readers see must not change by accident. The
few differences between the two are described in ``docs/RICHTEXT.md`` and tested in
``SanitizerChangeTests``.

Two behaviours are load-bearing and deliberately asserted:

* ``data-*`` / ``aria-*`` attributes are *removed*: the entries in the contract
  are literal names, not wildcards.
* ``data:`` is an allowed protocol for the source of an image, and for nothing
  else.
"""
import dataclasses
import re
import threading
from importlib.metadata import version
from pathlib import Path
from typing import ClassVar

import nh3
from django.conf import settings
from django.template.loader import render_to_string
from django.test import SimpleTestCase
from django.utils.safestring import SafeString, mark_safe
from lxml import html as lxml_html

from core.richtext import RICHTEXT_CONTRACT, render_content, render_page_content
from core.richtext.contract import (
    ALLOWED_ATTRIBUTES,
    ALLOWED_CSS_PROPERTIES,
    ALLOWED_PROTOCOLS,
    ALLOWED_TAGS,
)
from core.richtext.outline import build_outline
from core.richtext.render import _KEEPING_BLOCKS, _STRICT
from core.text import _STRUCTURE, visible_text
from glossary.explanation import explanation_html


class AllowedTagContractTests(SimpleTestCase):
    """Every tag in the allow-list survives rendering in a representative,
    validly-nested snippet."""

    # tag -> (input, opening-tag substring that must survive)
    TAG_SNIPPETS: ClassVar[dict[str, tuple[str, str]]] = {
        "p": ("<p>x</p>", "<p"),
        "br": ("<p>a<br>b</p>", "<br"),
        "hr": ("<hr>", "<hr"),
        "blockquote": ("<blockquote>x</blockquote>", "<blockquote"),
        "pre": ("<pre>x</pre>", "<pre"),
        "code": ("<code>x</code>", "<code"),
        "span": ("<span>x</span>", "<span"),
        "h2": ("<h2>x</h2>", "<h2"),
        "h3": ("<h3>x</h3>", "<h3"),
        "h4": ("<h4>x</h4>", "<h4"),
        "h5": ("<h5>x</h5>", "<h5"),
        "ul": ("<ul><li>x</li></ul>", "<ul"),
        "ol": ("<ol><li>x</li></ol>", "<ol"),
        "li": ("<ul><li>x</li></ul>", "<li"),
        "strong": ("<strong>x</strong>", "<strong"),
        "em": ("<em>x</em>", "<em"),
        "u": ("<u>x</u>", "<u"),
        "s": ("<s>x</s>", "<s"),
        "sub": ("<sub>x</sub>", "<sub"),
        "sup": ("<sup>x</sup>", "<sup"),
        "b": ("<b>x</b>", "<b"),
        "i": ("<i>x</i>", "<i"),
        "a": ('<a href="https://e.com">x</a>', "<a"),
        "img": ('<img src="https://e.com/a.png" alt="a">', "<img"),
        "figure": ("<figure><figcaption>c</figcaption></figure>", "<figure"),
        "figcaption": ("<figure><figcaption>c</figcaption></figure>", "<figcaption"),
        "table": ("<table><tbody><tr><td>d</td></tr></tbody></table>", "<table"),
        "thead": (
            "<table><thead><tr><th>h</th></tr></thead></table>",
            "<thead",
        ),
        "tbody": ("<table><tbody><tr><td>d</td></tr></tbody></table>", "<tbody"),
        "tr": ("<table><tbody><tr><td>d</td></tr></tbody></table>", "<tr"),
        "th": ("<table><thead><tr><th>h</th></tr></thead></table>", "<th"),
        "td": ("<table><tbody><tr><td>d</td></tr></tbody></table>", "<td"),
        "div": ("<div>x</div>", "<div"),
        "section": ("<section>x</section>", "<section"),
        "article": ("<article>x</article>", "<article"),
        "header": ("<header>x</header>", "<header"),
        "footer": ("<footer>x</footer>", "<footer"),
        "nav": ("<nav>x</nav>", "<nav"),
    }

    def test_every_allowed_tag_has_a_representative_case(self):
        self.assertEqual(set(self.TAG_SNIPPETS), set(ALLOWED_TAGS))

    def test_allowed_tags_survive_rendering(self):
        for tag, (html, expected_open) in self.TAG_SNIPPETS.items():
            with self.subTest(tag=tag):
                out = render_content(html)
                self.assertIn(expected_open, out)


class ForbiddenTagContractTests(SimpleTestCase):
    """Tags outside the allow-list are stripped as elements (their inert
    text content may remain, exactly as ``strip=True`` has always done)."""

    # tag -> input using that tag; the element must not survive
    FORBIDDEN: ClassVar[dict[str, str]] = {
        "script": "<script>alert(1)</script>keep",
        "style": "<style>.x{color:red}</style>keep",
        "iframe": '<iframe src="https://e.com"></iframe>keep',
        "object": "<object>keep</object>",
        "embed": '<embed src="x">keep',
        "form": "<form>keep</form>",
        "input": '<input value="x">keep',
        "button": "<button>keep</button>",
        "h1": "<h1>keep</h1>",
        "caption": "<table><caption>keep</caption><tbody><tr><td>d</td></tr></tbody></table>",
        "colgroup": "<table><colgroup><col></colgroup><tbody><tr><td>d</td></tr></tbody></table>",
        "marquee": "<marquee>keep</marquee>",
    }

    def test_forbidden_tags_are_stripped(self):
        for tag, html in self.FORBIDDEN.items():
            with self.subTest(tag=tag):
                out = render_content(html)
                self.assertNotIn(f"<{tag}", out)

    def test_script_content_becomes_inert_text_exactly_as_before(self):
        # strip=True keeps the disallowed element's text, but never the tag.
        self.assertEqual(render_content("<script>alert(1)</script>x"), "alert(1)x")


class AllowedAttributeContractTests(SimpleTestCase):
    """Representative per-tag allowed attributes survive."""

    def test_global_attributes_survive(self):
        out = render_content('<p class="c" id="i" style="color:red">x</p>')
        self.assertIn('class="c"', out)
        self.assertIn('id="i"', out)
        self.assertIn("color:red", out)

    def test_anchor_attributes_survive(self):
        out = render_content(
            '<a href="https://e.com" title="t" rel="nofollow" target="_blank">x</a>'
        )
        for token in ('href="https://e.com"', 'title="t"', 'rel="nofollow"', 'target="_blank"'):
            self.assertIn(token, out)

    def test_image_attributes_survive(self):
        out = render_content(
            '<img src="https://e.com/a.png" alt="a" title="t" width="10" height="20" loading="lazy">'
        )
        for token in ('src="https://e.com/a.png"', 'alt="a"', 'title="t"',
                      'width="10"', 'height="20"', 'loading="lazy"'):
            self.assertIn(token, out)

    def test_table_and_cell_attributes_survive(self):
        out = render_content(
            '<table border="1" cellpadding="2" cellspacing="0">'
            "<tbody><tr><td colspan=\"2\" rowspan=\"3\">d</td></tr></tbody></table>"
        )
        for token in ('border="1"', 'cellpadding="2"', 'cellspacing="0"',
                      'colspan="2"', 'rowspan="3"'):
            self.assertIn(token, out)


class ForbiddenAttributeContractTests(SimpleTestCase):
    """Event handlers, unknown attributes, and (per the documented baseline)
    data-*/aria-* are removed."""

    def test_event_handler_is_removed(self):
        out = render_content('<img src="x" onerror="alert(1)">')
        self.assertNotIn("onerror", out)
        self.assertEqual(out, '<img src="x">')

    def test_unknown_attribute_is_removed(self):
        self.assertEqual(render_content('<p foo="bar">x</p>'), "<p>x</p>")

    def test_data_and_aria_attributes_are_stripped_baseline(self):
        # "data-*"/"aria-*" are literal names, not wildcards, so concrete
        # data-*/aria-* attributes are stripped.
        self.assertEqual(
            render_content('<div data-x="1" aria-label="y" class="z">t</div>'),
            '<div class="z">t</div>',
        )


class ProtocolContractTests(SimpleTestCase):
    """Allowed protocols pass; others have their URL attribute dropped."""

    def test_allowed_link_protocols_survive(self):
        self.assertIn('href="https://e.com"', render_content('<a href="https://e.com">x</a>'))
        self.assertIn('href="http://e.com"', render_content('<a href="http://e.com">x</a>'))
        self.assertIn('href="mailto:a@b.co"', render_content('<a href="mailto:a@b.co">x</a>'))

    def test_data_protocol_on_image_is_kept_baseline(self):
        out = render_content('<img src="data:image/png;base64,AAAA" alt="a">')
        self.assertIn('src="data:image/png;base64,AAAA"', out)

    def test_data_protocol_on_a_link_is_removed(self):
        for address in ("data:text/html,x", " DATA:text/html,x", "da&#10;ta:text/html,x"):
            with self.subTest(address=address):
                self.assertEqual(render_content(f'<a href="{address}">x</a>'), "<a>x</a>")

    def test_dangerous_protocols_are_found_in_every_spelling(self):
        for address in ("JaVaScRiPt:alert(1)", " javascript:alert(1)", "java&#10;script:alert(1)", "java&Tab;script:alert(1)",
                        "javascript&colon;alert(1)", "&#x6A;avascript:alert(1)", "\x01javascript:alert(1)",
                        "vbscript:x", "file:///etc/passwd", "blob:https://e.com/1", "tel:123"):
            with self.subTest(address=address):
                self.assertEqual(render_content(f'<a href="{address}">x</a>'), "<a>x</a>")
                self.assertEqual(render_content(f'<img src="{address}" alt="a">'), '<img alt="a">')

    def test_addresses_within_the_site_stay_as_they_are(self):
        for address in ("/de/guides/", "#part", "?page=2", "../a", "//e.com/a", "/media/a%20b.png", ""):
            with self.subTest(address=address):
                self.assertEqual(render_content(f'<a href="{address}">x</a>'), f'<a href="{address}">x</a>')

    def test_javascript_protocol_is_stripped(self):
        self.assertEqual(render_content('<a href="javascript:alert(1)">x</a>'), "<a>x</a>")


class CssPropertyContractTests(SimpleTestCase):
    """Allowed inline-CSS properties survive (the sanitizer appends a
    trailing ';'); forbidden ones are dropped."""

    def test_allowed_css_properties_survive(self):
        out = render_content('<p style="color:red;margin-top:4px">x</p>')
        self.assertEqual(out, '<p style="color:red;margin-top:4px;">x</p>')

    def test_forbidden_css_property_is_removed(self):
        out = render_content('<p style="position:absolute">x</p>')
        self.assertEqual(out, '<p style="">x</p>')

    def test_forbidden_css_property_mixed_with_allowed(self):
        out = render_content('<p style="position:absolute;color:blue">x</p>')
        self.assertIn("color:blue", out)
        self.assertNotIn("position", out)


    def test_dangerous_css_is_removed_and_the_rest_stays(self):
        for bad in ("background-image:url(https://e.com/t.gif)", "background:url(javascript:alert(1))", "behavior:url(x.htc)",
                    "-moz-binding:url(x)", "position:fixed", "z-index:9", "content:'x'", "fill:red", "@import 'x'", "--x:1"):
            with self.subTest(css=bad):
                self.assertEqual(render_content(f'<p style="{bad};color:red">x</p>'), '<p style="color:red;">x</p>')

    def test_css_cannot_leave_its_attribute(self):
        out = render_content("<p style='color:red\"}</style><img src=x onerror=1>'>x</p>")
        self.assertEqual(out, '<p style="">x</p>')

    def test_spelling_of_a_property_does_not_matter(self):
        self.assertEqual(render_content('<p style="COLOR:red;POSITION:fixed;p\\6fsition:fixed">x</p>'), '<p style="COLOR:red;">x</p>')


class RendererValueContractTests(SimpleTestCase):
    """None / empty / text / broken HTML / unicode / entities / SafeString."""

    def test_none_returns_empty_safestring(self):
        out = render_content(None)
        self.assertEqual(out, "")
        self.assertIsInstance(out, SafeString)

    def test_empty_string_returns_empty_safestring(self):
        out = render_content("")
        self.assertEqual(out, "")
        self.assertIsInstance(out, SafeString)

    def test_falsy_non_string_returns_empty(self):
        # Mirrors the previous filter's ``if not html`` short-circuit.
        self.assertEqual(render_content(0), "")

    def test_plain_text_passes_through(self):
        self.assertEqual(render_content("just text"), "just text")

    def test_entities_are_not_double_escaped(self):
        self.assertEqual(render_content("a &amp; b &lt;c&gt;"), "a &amp; b &lt;c&gt;")

    def test_unicode_and_german_characters_preserved(self):
        self.assertEqual(render_content("Grüße — Straße €"), "Grüße — Straße €")

    def test_broken_html_does_not_raise_and_is_repaired(self):
        self.assertEqual(render_content("<p>unclosed <b>bold"), "<p>unclosed <b>bold</b></p>")

    def test_html_comment_is_removed(self):
        self.assertEqual(render_content("a<!-- c -->b"), "ab")

    def test_safestring_input_is_still_sanitized(self):
        # A SafeString carrying a disallowed element must still be cleaned.
        out = render_content(mark_safe("<script>alert(1)</script><b>x</b>"))
        self.assertNotIn("<script", out)
        self.assertIn("<b>x</b>", out)

    def test_output_is_deterministic(self):
        html = '<p style="color:red">x</p><a href="https://e.com">l</a>'
        self.assertEqual(render_content(html), render_content(html))


class ReturnTypeContractTests(SimpleTestCase):
    """Only the sanitized result is marked safe; forbidden content is gone
    from the underlying string, not merely escaped."""

    def test_output_is_safestring(self):
        self.assertIsInstance(render_content("<p>x</p>"), SafeString)

    def test_forbidden_content_absent_from_underlying_string(self):
        raw = str(render_content('<img src="x" onerror="alert(1)"><script>alert(2)</script>'))
        self.assertNotIn("onerror", raw)
        self.assertNotIn("<script", raw)


class IdempotencyContractTests(SimpleTestCase):
    """render_content(render_content(v)) == render_content(v)."""

    FIXTURES: ClassVar[dict[str, str]] = {
        "plain": "plain text no markup",
        "paragraph": "<p>Hello world</p>",
        "headings_list": "<h2>H</h2><ul><li>a</li></ul>",
        "dangerous": "<script>alert(1)</script><p>keep</p>",
        "event_handler": "<img src=x onerror=alert(1)>",
        "table": "<table><caption>c</caption><colgroup><col></colgroup><tbody><tr><td>1</td></tr></tbody></table>",
        "link": '<a href="https://e.com" title="t" rel="nofollow" target="_blank">l</a>',
        "image": '<img src="https://e.com/a.png" alt="a">',
        "inline_styles": '<p style="color:red;margin-top:4px">styled</p>',
        "nested": '<section><div class="box"><p>nested <strong>x</strong></p></div></section>',
        "entities": "a &amp; b &lt;c&gt;",
        "data_protocol": '<img src="data:image/png;base64,AAAA" alt="a">',
    }

    def test_rendering_is_idempotent(self):
        for name, html in self.FIXTURES.items():
            with self.subTest(fixture=name):
                once = render_content(html)
                twice = render_content(once)
                self.assertEqual(once, twice)


class AttackTests(SimpleTestCase):
    """Whatever comes in, only elements and attributes of the contract come out."""

    ATTACKS = (
        "<svg><script>alert(1)</script></svg>",
        "<svg onload=alert(1)>",
        "<svg><a xlink:href='javascript:alert(1)'><text>x</text></a></svg>",
        "<svg><animate attributeName=href values=javascript:alert(1) /></svg>",
        # RUSTSEC-2026-0716: the library in nh3 0.3.8 is affected if "math" and "set" are allowed.
        "<math><mi><set href='javascript:alert(1)'>x</set></mi></math>",
        "<math><mtext><table><mglyph><style><!--</style><img title='--&gt;&lt;img src=1 onerror=alert(1)&gt;'>",
        "<math><annotation-xml encoding='text/html'><img src=x onerror=alert(1)></annotation-xml></math>",
        "<svg></p><style><a id='</style><img src=1 onerror=alert(1)>'>",
        "<noscript><p title='</noscript><img src=x onerror=alert(1)>'>",
        "<p title='</p><img src=x onerror=alert(1)>'>x</p>",
        "<div lang='x' title='y' tabindex=1 onclick='alert(1)'>x</div>",
        "<form action='javascript:alert(1)'><button formaction='javascript:alert(1)'>x</button></form>",
        "<template><img src=x onerror=alert(1)></template>",
        "<!--><img src=x onerror=alert(1)>-->",
        "<b><p><i></b><table><a href=x><tr><td></a><img src=x onerror=alert(1)></table>",
        "<img src='x' srcset='javascript:alert(1)' onload=alert(1)//>",
        "<h1 onclick=alert(1) style='position:fixed'>x</h1>",
        "<a href='https://e.com' onmouseover=alert(1) ping='https://e.com'>x</a>",
        "<<script>script>alert(1)<</script>/script>",
    )

    def assert_contract(self, out, more=None):
        everywhere = set(ALLOWED_ATTRIBUTES["*"])
        for element in lxml_html.fragment_fromstring(str(out), create_parent="body").iterdescendants():
            self.assertIn(element.tag, ALLOWED_TAGS)
            allowed = everywhere | set(ALLOWED_ATTRIBUTES.get(element.tag, ())) | (more or {}).get(element.tag, set())
            self.assertLessEqual(set(element.attrib), allowed)
            for name in ("href", "src"):
                self.assertNotIn("javascript", element.get(name, ""))

    def test_only_the_contract_comes_out(self):
        for attack in self.ATTACKS:
            with self.subTest(attack=attack):
                out = render_content(attack)
                self.assertEqual(render_content(out), out)
                self.assert_contract(out)

    def test_known_holes_of_the_library_are_out_of_reach(self):
        """docs/RICHTEXT.md says why. RUSTSEC-2026-0716 needs "math" and "set", in any of the cleaners."""
        attack = "<math><set href='javascript:alert(1)'><mi>x</mi></set></math>"
        for cleaner in (_KEEPING_BLOCKS, _STRICT, _STRUCTURE):
            self.assertNotIn("javascript", cleaner.clean(attack))
            self.assertNotIn("<set", cleaner.clean(attack.replace("math", "p")))
        # RUSTSEC-2026-0592: only a function neither nh3 nor ammonia calls overflows.
        self.assertEqual(render_content(f"<a href='{'blob:' * 20_000}https://e.com/'>x</a>"), "<a>x</a>")

    def test_the_hole_is_closed_by_our_lists(self):
        """If this fails, nh3 has been updated: correct "The libraries inside nh3" in docs/RICHTEXT.md."""
        attack = '<math><set href="javascript:alert(1)"><mi>x</mi></set></math>'
        self.assertEqual(version("nh3"), "0.3.8")
        self.assertIn("javascript", nh3.clean(attack, tags={"math", "mi", "set"}, attributes={"set": {"href"}}))

    def test_only_two_files_call_the_library(self):
        """A third one would have a list of its own that no other test here knows."""
        base = Path(settings.BASE_DIR)
        folders = {path.parent for path in base.glob("*/__init__.py")}
        files = {path for folder in folders for path in folder.rglob("*.py") if "tests" not in path.parts}
        callers = {str(path.relative_to(base)) for path in files if re.search(r"(?m)^\s*(import|from) nh3\b", path.read_text())}
        self.assertEqual(callers, {"core/text.py", "core/richtext/render.py"})

    def test_every_step_after_the_sanitizer_keeps_the_contract(self):
        """Links, sizes of pictures, anchors and paragraphs are added to sanitized HTML."""
        heading = "<h2 title='\"><img src=x onerror=alert(1)>' id='\" onclick=alert(1) x=\"'>One <p></p><script>x</script></h2>"
        for attack in (*self.ATTACKS, heading, "<<p></p>script>alert(1)<<p></p>/script>", "a\n\n<b title='\n\n<img src=x onerror=alert(1)>'>b"):
            for hostile in (attack, attack + heading * 3):
                results = (render_page_content(hostile), build_outline(hostile)["body"], explanation_html(hostile))
                for step, out in zip(("links", "outline", "explanation"), results, strict=True):
                    with self.subTest(step=step, attack=hostile):
                        self.assert_contract(out, more={"img": {"srcset", "sizes", "decoding", "fetchpriority"}})

    def test_elements_with_rules_of_their_own_stay_forbidden(self):
        """Allowing one of these needs a new look at the advisories of ammonia."""
        self.assertFalse(set(ALLOWED_TAGS) & {
            "svg", "math", "set", "animate", "foreignobject", "style", "script", "title", "textarea", "noscript",
            "xmp", "iframe", "noembed", "noframes", "plaintext", "template", "select",
        })

    def test_bleach_is_gone(self):
        base = Path(settings.BASE_DIR)
        for name in ("requirements.in", "requirements.txt"):
            self.assertNotRegex((base / name).read_text(), r"(?m)^bleach\b")


class SanitizerChangeTests(SimpleTestCase):
    """What nh3 writes differently than bleach did (docs/RICHTEXT.md), and what must not differ."""

    def test_words_around_a_removed_block_stay_apart(self):
        self.assertEqual(render_content("<h1>One</h1><h6>Two</h6><p>x</p>"), "One\nTwo<p>x</p>")
        self.assertEqual(render_content("<dl><dt>Term</dt><dd>Text</dd></dl>"), "\nTerm\nText")

    def test_text_of_a_caption_stands_before_the_table(self):
        self.assertEqual(render_content("<table><caption>c</caption><tbody><tr><td>d</td></tr></tbody></table>"),
                         "c<table><tbody><tr><td>d</td></tr></tbody></table>")

    def test_entities_become_the_characters_they_stand_for(self):
        self.assertEqual(render_content("<p>&uuml; &ndash; &quot;x&quot;&nbsp;&amp; &lt;</p>"), '<p>ü – "x"&nbsp;&amp; &lt;</p>')

    def test_an_attribute_keeps_its_value(self):
        out = render_content("""<a title='"a" > b & c' href="/?a=1&amp;b=2">x</a>""")
        self.assertEqual(out, '<a title="&quot;a&quot; &gt; b &amp; c" href="/?a=1&amp;b=2">x</a>')

    def test_no_attribute_is_added(self):
        self.assertEqual(render_content('<a href="https://e.com" target="_blank">x</a>'), '<a href="https://e.com" target="_blank">x</a>')

    def test_drawings_and_formulas_are_removed_with_their_text(self):
        self.assertEqual(render_content("<p>a<svg><text>b</text></svg>c</p>"), "<p>ac</p>")

    def test_text_in_elements_named_like_a_drawing_stays(self):
        """nh3 alone would remove it. Prompts mark their parts like this."""
        for name in ("text", "list", "product", "condition", "set", "filter", "mi", "annotation-xml", "template", "context", "Text"):
            with self.subTest(name=name):
                self.assertEqual(render_content(f"<p>a</p><{name} x='1'>b <strong>c</strong></{name}><p>d</p>"),
                                 "<p>a</p>b <strong>c</strong><p>d</p>")
                self.assertEqual(visible_text(f"a <{name}>b</{name}> c"), "a b c")
        self.assertEqual(render_content("<p>&lt;text&gt;</p><a title='<list>'>x</a><textarea><set></textarea>"),
                         '<p>&lt;text&gt;</p><a title="&lt;list&gt;">x</a>&lt;set&gt;')

    def test_a_less_than_sign_swallows_nothing(self):
        for text in ("for all n<m it holds", "a <b", "x</y", "<p>one</p>a<b and c<d"):
            with self.subTest(text=text):
                kept = text.replace("<p>one</p>", "")
                self.assertTrue(render_content(text).endswith(kept.replace("<", "&lt;")), render_content(text))
                self.assertTrue(visible_text(text).endswith(kept))

    def test_source_text_of_raw_elements_stays_text(self):
        self.assertEqual(render_content("<noscript><b>x</b></noscript>"), "&lt;b&gt;x&lt;/b&gt;")

    def test_several_threads_may_use_it(self):
        results = []
        threads = [threading.Thread(target=lambda: results.append(render_content("<h1>a</h1><b onclick=x>b</b>"))) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(results, ["a<b>b</b>"] * 4)

    def test_every_blueprint_is_rendered_completely(self):
        """The blocks of the Studio lose neither an element nor a class."""
        for path in sorted((Path(settings.BASE_DIR) / "templates/content/richtext_snippets").glob("*.html")):
            with self.subTest(blueprint=path.stem):
                source = render_to_string(f"content/richtext_snippets/{path.name}").strip()
                before, after = (lxml_html.fragment_fromstring(str(text), create_parent="body") for text in (source, render_content(source)))
                self.assertEqual([(e.tag, e.get("class")) for e in after.iter()], [(e.tag, e.get("class")) for e in before.iter()])
                self.assertEqual(after.text_content(), before.text_content())


class GoldenMasterTests(SimpleTestCase):
    """Byte-for-byte output of representative content components, captured
    from the pre-Beta-11.2 filter. Any drift here is a public-rendering
    change and must fail."""

    GOLDEN: ClassVar[dict[str, tuple[str, str]]] = {
        "paragraph": ("<p>Hello world</p>", "<p>Hello world</p>"),
        "h2": ("<h2>Heading two</h2>", "<h2>Heading two</h2>"),
        "h3": ("<h3>Heading three</h3>", "<h3>Heading three</h3>"),
        "h4": ("<h4>Heading four</h4>", "<h4>Heading four</h4>"),
        "ul": ("<ul><li>one</li><li>two</li></ul>", "<ul><li>one</li><li>two</li></ul>"),
        "ol": ("<ol><li>first</li><li>second</li></ol>", "<ol><li>first</li><li>second</li></ol>"),
        "link": (
            '<a href="https://example.com" title="t" rel="nofollow" target="_blank">link</a>',
            '<a href="https://example.com" title="t" rel="nofollow" target="_blank">link</a>',
        ),
        "image": (
            '<img src="https://example.com/x.png" alt="alt" title="t" width="10" height="20" loading="lazy">',
            '<img src="https://example.com/x.png" alt="alt" title="t" width="10" height="20" loading="lazy">',
        ),
        "table": (
            (
                '<table border="1" cellpadding="2" cellspacing="0"><thead><tr><th colspan="2">H</th></tr></thead>'
                '<tbody><tr><td rowspan="2">c</td></tr></tbody></table>'
            ),
            (
                '<table border="1" cellpadding="2" cellspacing="0"><thead><tr><th colspan="2">H</th></tr></thead>'
                '<tbody><tr><td rowspan="2">c</td></tr></tbody></table>'
            ),
        ),
        "blockquote": ("<blockquote>quoted</blockquote>", "<blockquote>quoted</blockquote>"),
        "inline_code": ("<p>use <code>x=1</code> here</p>", "<p>use <code>x=1</code> here</p>"),
        "codeblock": ("<pre><code>def f():\n    pass</code></pre>", "<pre><code>def f():\n    pass</code></pre>"),
        "callout_classes": (
            '<div class="callout callout-tip" id="c1">Tip content</div>',
            '<div class="callout callout-tip" id="c1">Tip content</div>',
        ),
        "nested": (
            (
                '<section><header><h2>Title</h2></header><div class="box"><p>Para with '
                '<strong>bold</strong> and <em>em</em> and <a href="mailto:a@b.co">mail</a>.</p>'
                "<ul><li>li1</li></ul></div><footer>foot</footer></section>"
            ),
            (
                '<section><header><h2>Title</h2></header><div class="box"><p>Para with '
                '<strong>bold</strong> and <em>em</em> and <a href="mailto:a@b.co">mail</a>.</p>'
                "<ul><li>li1</li></ul></div><footer>foot</footer></section>"
            ),
        ),
    }

    def test_golden_master_output_is_stable(self):
        for name, (html, expected) in self.GOLDEN.items():
            with self.subTest(component=name):
                self.assertEqual(str(render_content(html)), expected)


class ContractStructureTests(SimpleTestCase):
    """The immutable RICHTEXT_CONTRACT mirrors the canonical primitive
    allow-lists the renderer actually uses (single source of truth)."""

    def test_contract_tags_match_allow_list(self):
        self.assertEqual(RICHTEXT_CONTRACT.tags, tuple(ALLOWED_TAGS))

    def test_contract_protocols_match_allow_list(self):
        self.assertEqual(RICHTEXT_CONTRACT.protocols, tuple(ALLOWED_PROTOCOLS))

    def test_contract_css_properties_match_allow_list(self):
        self.assertEqual(RICHTEXT_CONTRACT.css_properties, tuple(ALLOWED_CSS_PROPERTIES))

    def test_contract_attributes_match_allow_list(self):
        self.assertEqual(
            RICHTEXT_CONTRACT.attributes,
            {tag: tuple(attrs) for tag, attrs in ALLOWED_ATTRIBUTES.items()},
        )

    def test_contract_is_frozen(self):
        with self.assertRaises(dataclasses.FrozenInstanceError):
            RICHTEXT_CONTRACT.tags = ()  # type: ignore[misc]
