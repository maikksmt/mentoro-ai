"""Fonts keep their licence, and reduced files match what the pages ask for."""
from __future__ import annotations

import re
from pathlib import Path

from django.conf import settings
from django.template.loader import render_to_string
from django.test import SimpleTestCase

FONTS = Path(settings.BASE_DIR) / "static/fonts"


class FontTests(SimpleTestCase):
    def test_every_font_comes_with_its_licence(self):
        folders = {path.parent for path in FONTS.rglob("*.woff2")}
        self.assertTrue(folders)
        for folder in folders:
            with self.subTest(folder=folder.name):
                text = (folder / "OFL.txt").read_text()
                self.assertTrue(text.startswith("Copyright"))
                self.assertIn("SIL OPEN FONT LICENSE Version 1.1", text)
                self.assertIn(f"`{folder.name}`", (FONTS / "README.md").read_text())

    def test_reduced_files_hold_the_characters_the_stylesheet_expects(self):
        script = (Path(settings.BASE_DIR) / "scripts/subset_fonts.sh").read_text()
        characters = re.search(r'CHARACTERS="([^"]+)"', script)[1].split(",")
        css = (Path(settings.BASE_DIR) / "assets/css/base.css").read_text()
        ranges = re.findall(r"-latin\.woff2'\)[^}]*unicode-range: ([^;]+);", css)
        self.assertEqual(len(ranges), len(list(FONTS.rglob("*-latin.woff2"))))
        self.assertTrue(ranges)
        for expected in ranges:
            self.assertEqual(expected.split(", "), characters)

    def test_the_fonts_every_page_needs_come_with_the_stylesheet(self):
        """Otherwise the text moves once they arrive. An address the stylesheet does not use would be loaded twice."""
        html, css = render_to_string("partials/_font_preload.html"), (Path(settings.BASE_DIR) / "assets/css/input.css").read_text()
        addresses = re.findall(r'<link rel="preload" href="([^"]+)" as="font" type="font/woff2" crossorigin>', html)
        self.assertEqual(len(addresses), 2)
        for address in addresses:
            # Production adds a checksum before the ending.
            name = re.sub(r"\.[0-9a-f]{12}(?=\.woff2$)", "", address).rsplit("/", 1)[1]
            self.assertIn(f'/{name}")', css)
        for base in ("templates/base.html", "templates/studio/base.html"):
            text = (Path(settings.BASE_DIR) / base).read_text()
            self.assertLess(text.index("_font_preload.html"), text.index("css/output.css"), base)
