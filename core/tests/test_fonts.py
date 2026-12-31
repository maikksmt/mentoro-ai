"""Fonts keep their licence, and reduced files match what the pages ask for."""
from __future__ import annotations

import re
from pathlib import Path

from django.conf import settings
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

    def test_a_font_of_the_device_keeps_the_place_until_ours_arrives(self):
        """Without these measures the text moves once the fonts are there. Preloading them holds back the page."""
        base = Path(settings.BASE_DIR)
        css, tokens = (base / "assets/css/input.css").read_text(), (base / "assets/css/tokens.css").read_text()
        for name, weights in (("Lexend", (400, 500, 600, 700)), ("Source Sans 3", (400, 500, 600, 700))):
            self.assertIn(f'"{name}", "{name} Fallback", system-ui', tokens)
            faces = [face for face in re.findall(r"@font-face \{[^}]+\}", css) if f'font-family: "{name} Fallback"' in face]
            ours = [face for face in re.findall(r"@font-face \{[^}]+\}", css) if f'font-family: "{name}"' in face and "italic;" not in face]
            ranges = [re.search(r"unicode-range: ([^;]+);", face)[1] for face in ours]
            for face in faces:
                self.assertNotIn("url(", face)
                # An arrow or a tick is in none of our fonts and comes from the system, not from Arial.
                self.assertIn(f"unicode-range: {', '.join(ranges)};", face)
                for measure in ("size-adjust", "ascent-override", "descent-override", "line-gap-override"):
                    self.assertRegex(face, rf"{measure}: [\d.]+%;")
            upright = [re.search(r"font-weight: (\d+) (\d+);", face) for face in faces if "italic;" not in face]
            for weight in weights:
                self.assertEqual(sum(int(low) <= weight <= int(high) for low, high in (m.groups() for m in upright)), 1)
        for template in ("templates/base.html", "templates/studio/base.html"):
            self.assertNotIn('as="font"', (base / template).read_text(), template)
