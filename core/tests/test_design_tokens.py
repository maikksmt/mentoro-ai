"""One source for the values of the design, and nothing beside it (docs/DESIGN_TOKENS.md)."""
from __future__ import annotations

import copy
import json
import re
import tempfile
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

from scripts import build_tokens as tokens

ROOT = Path(settings.BASE_DIR)
CSS = ROOT / "assets/css"
INPUT = re.sub(r"/\*.*?\*/", "", (CSS / "input.css").read_text(), flags=re.DOTALL)
BASE = re.sub(r"/\*.*?\*/", "", (CSS / "base.css").read_text(), flags=re.DOTALL)
AREAS = ("guide", "prompt", "tool", "usecase", "glossary")


def declared(output: str) -> dict:
    data = tokens.load()
    values = tokens.resolve(data)
    return {name: values[name] for group in data["groups"].values() if group["output"] == output for name in group["tokens"]}


class SourceTests(SimpleTestCase):
    def test_every_colour_exists_for_both_themes(self):
        """A colour that is the same in light and dark needs a reason and stands here."""
        same = {"white", "on-white", "brand-seal", "footer-text", "footer-strong", "footer-line", "footer-accent", "error-field"}
        data = tokens.load()
        values = tokens.resolve(data)
        found = {name for group in ("brand", "base", "area", "action", "status") for name in data["groups"][group]["tokens"]
                 if values[name]["light"] == values[name]["dark"]}
        self.assertEqual(found, same)

    def test_required_contrasts(self):
        data = tokens.load()
        values = tokens.resolve(data)
        checked = {name for rule in data["contrast"] for name in (*rule["of"], *rule["on"])}
        for name in (*AREAS, *(f"{area}-{part}" for area in AREAS for part in ("fill", "tint")), "color-base-content",
                     "color-primary", "color-primary-content", "quiet", "field", "footer-text", "error-text"):
            self.assertIn(name, checked, "the source asks for no contrast of this colour")
        for rule in data["contrast"]:
            for ground in rule["on"]:
                for name in rule["of"]:
                    for theme in tokens.THEMES:
                        with self.subTest(rule["about"], of=name, on=ground, theme=theme):
                            found = tokens.contrast(values[name][theme], values[ground][theme])
                            self.assertGreaterEqual(round(found, 2), rule["min"])

    def test_contrast_is_calculated_as_in_wcag(self):
        pairs = (("#000000", "#ffffff"), ("#777777", "#ffffff"), ("#336699", "#336699"))
        self.assertEqual([round(tokens.contrast(*pair), 2) for pair in pairs], [21.0, 4.48, 1.0])

    def test_mistakes_are_refused(self):
        good = tokens.load()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "tokens.json"

            def refused(change, reason):
                data = copy.deepcopy(good)
                change(data["groups"]["action"])
                path.write_text(json.dumps(data))
                with self.subTest(reason), self.assertRaisesRegex(tokens.TokenError, reason):
                    tokens.load(path)

            primary = "color-primary"
            refused(lambda group: group["tokens"][primary].pop("dark"), "light and dark")
            refused(lambda group: group["tokens"][primary].update(light=" "), "none of them empty")
            refused(lambda group: group["tokens"][primary].update(light="#fff; color: red"), "semicolon")
            refused(lambda group: group["tokens"][primary].update(light="{missing}"), "missing, which does not exist")
            refused(lambda group: group["tokens"][primary].update(light="{color-primary}"), "circle")
            refused(lambda group: group["tokens"].update({"Wrong_Name": {"value": "1px", "use": "x"}}), "small letters")
            refused(lambda group: group["tokens"].update({"radius-box": {"value": "1px", "use": "x"}}), "two groups: radius-box")
            refused(lambda group: group.pop("output"), "output")
            path.write_text('{"groups": {"a": 1, "a": 2}}')
            with self.assertRaisesRegex(tokens.TokenError, "twice: a"):
                tokens.load(path)


class StylesheetTests(SimpleTestCase):
    def test_tokens_css_is_what_the_source_says(self):
        self.assertIsNone(tokens.main(["--check"]))

    def test_the_built_stylesheet_carries_the_current_values(self):
        """The build shortens numbers and colours, so those differences do not count."""
        def plain(text):
            text = re.sub(r"\b(\d+)ms\b", lambda ms: f"{int(ms[1]) / 1000}s", text.lower().replace("'", '"'))
            text = re.sub(r"#([0-9a-f])\1([0-9a-f])\2([0-9a-f])\3\b", r"#\1\2\3", text)
            return re.sub(r"\b0(\.\d)", r"\1", re.sub(r"\s+", "", text))

        built = plain((ROOT / "static/css/output.css").read_text())
        for name, value in declared("css").items():
            if "rgb(" in value["light"]:
                continue  # becomes a hex value with transparency
            for theme in tokens.THEMES:
                self.assertTrue(plain(f"--{name}:{value[theme]}") in built, f"{name}, {theme}: run npm run build")

    def test_the_stylesheet_holds_no_values_of_its_own(self):
        rules = re.sub(r"@font-face\s*{.*?}", "", INPUT, flags=re.DOTALL)
        for pattern, what in (
            (r"#[0-9a-fA-F]{3,8}\b(?=[^{}]*;)|\b(?:rgba?|hsla?|oklch|oklab)\(", "colour"),
            (r"(?:font-size|line-height|letter-spacing|font-weight):\s*(?!\s|var\(|inherit|normal)[^;]+", "type"),
            (r"(?<!-)font-family:\s*(?!\s|var\(|inherit)[^;]+", "font"),
            (r"border(?:-[a-z]+)*-radius:\s*(?!\s|0;|50%|inherit)(?!(?:var\(--radius-[a-z-]+\)|0| )+;)[^;]+", "radius"),
            # 100vmax: a band up to the edge of the window, no shadow
            (r"(?:box-shadow|transition|animation)(?:-duration)?:\s*(?!\s|none|var\(|0 0 0 100vmax var\()[^;]+", "shadow or motion"),
        ):
            with self.subTest(what):
                self.assertEqual(re.findall(pattern, rules), [], "belongs into assets/css/tokens.json")

    def test_there_is_no_second_palette(self):
        self.assertNotIn("daisyui/theme", BASE)
        self.assertEqual(re.findall(r"--(?:color|radius)-[\w-]+:\s*[^;]*(?:#|oklch|rgb|\d)[^;]*;", BASE), [])
        rules = re.sub(r"/\*.*?\*/|url\([^)]*\)", "", BASE, flags=re.DOTALL)
        self.assertEqual(re.findall(r"[^\n]*(?:#[0-9a-fA-F]{3,8}\b(?=[^{}]*;)|\b(?:rgba?|hsla?|oklch|oklab)\()[^\n]*", rules), [])

    def test_every_variable_exists(self):
        known = set(declared("css")) | set(re.findall(r"--([a-z0-9-]+)\s*:", INPUT + BASE))
        used = set(re.findall(r"var\(--([a-z0-9-]+)", INPUT))
        self.assertEqual(used - known - {"spacing"}, set())  # --spacing comes from Tailwind

    def test_every_token_is_used(self):
        """color-*, font-* and the like also work through the classes of DaisyUI and Tailwind."""
        source = json.dumps(tokens.load())
        for name in declared("css"):
            if not name.startswith(("color-", "font-", "radius-", "text-", "leading-", "tracking-", "container-")):
                self.assertTrue(re.search(rf"--{name}[),]", INPUT + BASE) or f"{{{name}" in source, name)

    def test_header_menus_stay_closed_in_browsers_without_popovers(self):
        # Those ignore the attribute `popover` and would show language and account all the time.
        built = (ROOT / "static/css/output.css").read_text()
        self.assertRegex(built, r"@supports not selector\(:popover-open\)\s*\{\s*\.header-menu\s*\{\s*display:\s*none")

    def test_breakpoints(self):
        """min-width stands in the list; max-width is one step below."""
        used = set()
        queries = " ".join(re.findall(r"@(?:media|container)[^{]+", INPUT))
        for kind, number, unit in re.findall(r"\((min|max)-width:\s*([\d.]+)(px|rem)\)", queries):
            used.add(f"{int(float(number)) + (unit == 'px' and kind == 'max')}{unit}")
        self.assertEqual(used, {value["light"] for value in declared("media").values()})


class FileTests(SimpleTestCase):
    def test_the_mark_has_the_colours_of_the_tokens(self):
        values = declared("files")
        light, dark = ({name: value[theme] for name, value in values.items()} for theme in tokens.THEMES)
        mark = ("brand-berry", "brand-blue", "brand-overlap")
        expected = {
            "zeichen-hell": {light[name] for name in mark},
            "zeichen-dunkel": {dark[name] for name in mark},
            **{f"siegel{size}": {light["brand-seal"], *(dark[name] for name in mark)} for size in ("", "-klein")},
        }
        files = {path.stem: path.read_text() for path in (ROOT / "static/marke").glob("*.svg")}
        self.assertEqual(set(files), set(expected))
        for name, colours in expected.items():
            drawing = re.sub(r"<mask.*?</mask>", "", files[name], flags=re.DOTALL)  # white in a mask is no colour
            self.assertEqual({colour.lower() for colour in re.findall(r"#[0-9a-fA-F]{6}\b", drawing)}, colours, name)

    def test_emails_use_the_colours_of_the_tokens(self):
        """Mail clients know no variables, so the frame repeats the values."""
        known = {value[theme] for value in declared("css").values() for theme in tokens.THEMES}
        for path in (ROOT / "templates/emails/base.html", *(ROOT / "templates/emails/components").glob("*.html")):
            with self.subTest(path.name):
                self.assertEqual(set(re.findall(r"#[0-9a-f]{3,8}\b", path.read_text())) - known, set())

    def test_every_icon_has_one_meaning(self):
        listed = re.findall(r"^\| `([a-z0-9-]+)` \|", (ROOT / "docs/ICONS.md").read_text(), flags=re.MULTILINE)
        self.assertEqual(len(listed), len(set(listed)))
        used = set()
        for folder in (ROOT / "templates", ROOT / "search/templates"):
            for path in folder.rglob("*.html"):
                used.update(re.findall(r'(?:heroicon_\w+|(?<!-)\bicon=)\s*"([a-z0-9-]+)"', path.read_text()))
        self.assertEqual(used - set(listed), set(), "add the meaning to docs/ICONS.md")
        self.assertEqual(set(listed) - used, set(), "no template uses it any more")
