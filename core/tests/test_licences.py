"""Every picture and font has a line that says who made it and what may be done with it."""
import json
import re
from fnmatch import fnmatch
from pathlib import Path

from django.conf import settings
from django.template.loader import render_to_string
from django.test import SimpleTestCase

BASE = Path(settings.BASE_DIR)
NOTICE = "GPL-3.0-or-later, with additional terms under its section 7 (c) and (e): docs/BRAND_ASSETS_LICENSE.md"
BRAND_FILE = re.compile(r"marke/|img/(?:favicon|apple-touch|logo-512|og-)|ai-history/og-")
KINDS = {".png", ".jpg", ".jpeg", ".webp", ".avif", ".gif", ".svg", ".ico", ".woff2", ".mp4"}


class LicenceTests(SimpleTestCase):
    def test_every_asset_is_listed(self):
        brand = (BASE / "docs/BRAND_ASSETS_LICENSE.md").read_text()
        history = (BASE / "docs/AI_HISTORY_ASSETS.md").read_text()
        table = brand[brand.index("## Which licence") : brand.index("## The GPL stays whole")]
        listed = [name + ("*" if name.endswith("/") else "") for name in re.findall(r"`((?:static|templates)/[^`]+)`", table)]
        listed.remove("static/img/ai-history/*")  # each of these has a line of its own
        pictures = re.findall(r"`([a-z][a-z0-9-]*)(?:\.webp)?`", history)
        for path in (BASE / "static").rglob("*"):
            if path.suffix not in KINDS:
                continue
            name = path.relative_to(BASE).as_posix()
            with self.subTest(asset=name):
                in_history = path.parent.name == "ai-history" and re.sub(r"-\d+$", "", path.stem) in pictures
                self.assertTrue(in_history or any(fnmatch(name, pattern) for pattern in listed), "no licence is written down")

    def test_bundled_software_is_listed(self):
        notices = (BASE / "docs/THIRD_PARTY_NOTICES.md").read_text()
        for name in ("tinymce", "klaro", "htmx.org", "tailwindcss", "@tailwindcss/typography", "daisyui"):
            version = json.loads((BASE / "package.json").read_text())["devDependencies"].get(name)
            with self.subTest(package=name):
                self.assertIn(version or name, notices.lower())
        self.assertIn("The above copyright notice and this permission notice shall be included", notices)

    def test_the_software_is_under_the_gpl_everywhere(self):
        self.assertIn("Version 3, 29 June 2007", (BASE / "LICENSE.txt").read_text())
        self.assertEqual(json.loads((BASE / "package.json").read_text())["license"], "GPL-3.0-or-later")
        self.assertEqual(json.loads((BASE / "package-lock.json").read_text())["packages"][""]["license"], "GPL-3.0-or-later")

    def test_section_7_is_named_in_the_files_it_applies_to(self):
        """The GPL asks for it. A file that brings in a brand asset needs the notice and a line in the list."""
        brand = (BASE / "docs/BRAND_ASSETS_LICENSE.md").read_text()
        part = brand[brand.index("**Two terms of section 7") : brand.index("A file of the software without this notice")]
        listed = set(re.findall(r"`([^`]+)`", part))
        apps = [path.parent for path in BASE.glob("*/__init__.py") if path.parent.name != "e2e"]
        sources = [*apps, BASE / "assets", BASE / "templates"]
        noticed = set()
        for path in (path for top in sources for path in top.rglob("*")):
            if path.suffix not in {".py", ".html", ".txt", ".css", ".js"} or "tests" in path.parts:
                continue
            name, text = path.relative_to(BASE).as_posix(), path.read_text()
            if NOTICE in text:
                noticed.add(name)
            elif BRAND_FILE.search(text):
                self.fail(f"{name} brings in a brand asset without the notice")
        self.assertEqual(noticed, listed)

    def test_brand_drawings_lie_apart_from_the_software(self):
        template = (BASE / "templates/partials/_kind_icon.html").read_text()
        self.assertNotIn("<path", template)
        for kind in ("guide", "prompt", "tool", "usecase", "glossary"):
            drawing = (BASE / f"templates/marke/area-{kind}.html").read_text()
            self.assertNotIn("{%", drawing)
            self.assertIn(drawing, render_to_string("partials/_kind_icon.html", {"kind": kind}))
