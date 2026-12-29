import re

from django.test import TestCase
from django.utils import translation


class SkipLinkTests(TestCase):
    """Beta 8.5: a keyboard-only skip link jumps past header/nav to <main>."""

    def _get_home_html(self):
        with translation.override("en"):
            resp = self.client.get("/", follow=True)
        self.assertEqual(resp.status_code, 200)
        return resp.content.decode()

    def test_skip_link_targets_main_content(self):
        html = self._get_home_html()
        self.assertIn('href="#main-content"', html)

    def test_skip_link_has_accessible_english_text(self):
        html = self._get_home_html()
        match = re.search(r'<a href="#main-content"[^>]*>\s*Skip to main content\s*</a>', html)
        self.assertIsNotNone(match, "skip link text not found")

    def test_skip_link_appears_before_the_navbar(self):
        html = self._get_home_html()
        skip_pos = html.index('href="#main-content"')
        navbar_pos = html.index('<div class="navbar')
        self.assertLess(skip_pos, navbar_pos)

    def test_main_content_id_exists_exactly_once(self):
        html = self._get_home_html()
        self.assertEqual(html.count('id="main-content"'), 1)

    def test_main_content_id_is_on_the_main_landmark(self):
        html = self._get_home_html()
        self.assertEqual(html.count("<main"), 1)
        match = re.search(r'<main[^>]*id="main-content"', html)
        self.assertIsNotNone(match, "id=main-content is not on the <main> element")

    def test_skip_link_is_not_hidden_from_assistive_tech(self):
        html = self._get_home_html()
        match = re.search(r'<a href="#main-content"[^>]*>', html)
        self.assertIsNotNone(match)
        tag = match.group(0)
        self.assertNotIn("display:none", tag.replace(" ", ""))
        self.assertNotIn("visibility:hidden", tag.replace(" ", ""))
        self.assertNotIn("hidden", tag)
        self.assertNotIn('aria-hidden="true"', tag)

    def test_skip_link_uses_focus_reveal_pattern(self):
        html = self._get_home_html()
        match = re.search(r'<a href="#main-content"\s+class="([^"]*)"', html)
        self.assertIsNotNone(match)
        classes = match.group(1)
        self.assertIn("sr-only", classes)
        self.assertIn("focus:not-sr-only", classes)


class RetiredRoadmapTests(TestCase):
    """The roadmap left the home page in December 2026, when everything on it was there."""

    def test_nothing_of_it_is_left_and_ideas_still_have_a_place(self):
        for language in ("de", "en"):
            html = self.client.get(f"/{language}/").content.decode()
            self.assertNotIn("featuresmodal", html)
            self.assertNotIn("roadmap", html.lower())
            self.assertIn('href="https://github.com/maikksmt/mentoro-ai/discussions"', html)


class DecorativeIconTests(TestCase):
    """Beta 9.9: raw (non-heroicon) SVGs used purely as decoration next to
    an already-labelled control must not double-announce themselves to
    screen readers. Heroicon-rendered icons already carry aria-hidden by
    default (see the heroicons package's `_render_icon`) and aren't
    re-tested here."""

    def _get_home_html(self):
        with translation.override("en"):
            resp = self.client.get("/", follow=True)
        self.assertEqual(resp.status_code, 200)
        return resp.content.decode()

    def test_search_icon_svg_is_hidden(self):
        html = self._get_home_html()
        # locate the opening <svg ...> tag that precedes this path's d= prefix
        start = html.index('d="M21 21l-6-6')
        svg_start = html.rindex("<svg", 0, start)
        svg_tag = html[svg_start:html.index(">", svg_start) + 1]
        self.assertIn('aria-hidden="true"', svg_tag)
        self.assertIn('focusable="false"', svg_tag)

    def test_theme_toggle_icons_are_hidden(self):
        html = self._get_home_html()
        for cls in ("swap-on", "swap-off"):
            with self.subTest(cls=cls):
                start = html.index(f'class="{cls}')
                svg_start = html.rindex("<svg", 0, start)
                svg_tag = html[svg_start:html.index(">", svg_start) + 1]
                self.assertIn('aria-hidden="true"', svg_tag)
                self.assertIn('focusable="false"', svg_tag)


class NoFalseButtonRoleOnPlainLinksTests(TestCase):
    """Beta 9.9: role="button"/aria-pressed were left over on ordinary
    navigating <a> links (header login/logout, glossary A-Z + pagination,
    starter guide card, author info card) - none of them are real toggle
    controls, so the false button semantics are removed. Real toggles
    (theme switch checkbox, mobile-nav trigger's aria-expanded) are
    untouched and not covered by this test."""

    def test_home_header_has_no_false_button_role(self):
        with translation.override("en"):
            resp = self.client.get("/", follow=True)
        html = resp.content.decode()
        self.assertNotIn('role="button"', html)
        self.assertNotIn("aria-pressed", html)

    def test_glossary_list_has_no_false_button_role(self):
        with translation.override("en"):
            resp = self.client.get("/en/glossary/")
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode()
        self.assertNotIn('role="button"', html)
        self.assertNotIn("aria-pressed", html)
