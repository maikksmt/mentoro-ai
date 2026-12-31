"""Every picture and font has a line that says who made it and what may be done with it."""
import re
from fnmatch import fnmatch
from pathlib import Path

from django.conf import settings
from django.template.loader import render_to_string
from django.test import SimpleTestCase

BASE = Path(settings.BASE_DIR)
KINDS = {".png", ".jpg", ".jpeg", ".webp", ".avif", ".gif", ".svg", ".ico", ".woff2", ".mp4"}


class LicenceTests(SimpleTestCase):
    def test_every_asset_is_listed(self):
        brand = (BASE / "docs/BRAND_ASSETS_LICENSE.md").read_text()
        history = (BASE / "docs/AI_HISTORY_ASSETS.md").read_text()
        table = brand[brand.index("## Which licence") : brand.index("## Brand assets")]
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

    def test_brand_drawings_lie_apart_from_the_software(self):
        template = (BASE / "templates/partials/_kind_icon.html").read_text()
        self.assertNotIn("<path", template)
        for kind in ("guide", "prompt", "tool", "usecase", "glossary"):
            drawing = (BASE / f"templates/marke/area-{kind}.html").read_text()
            self.assertNotIn("{%", drawing)
            self.assertIn(drawing, render_to_string("partials/_kind_icon.html", {"kind": kind}))
