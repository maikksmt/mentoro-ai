"""Texts of the interface arrive in the language of the page."""
from __future__ import annotations

import ast
import os
import re
import tempfile
from pathlib import Path

import polib
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase, override_settings

from core.checks import compiled_translations

BASE = Path(settings.BASE_DIR)


class CatalogueTests(SimpleTestCase):
    def test_every_text_has_a_german_translation(self):
        for path in sorted(BASE.glob("locale*/de/LC_MESSAGES/*.po")):
            for entry in polib.pofile(str(path)):
                if not entry.obsolete:
                    with self.subTest(file=path.name, msgid=entry.msgid):
                        # Not translated, or fuzzy: gettext would show the English text.
                        self.assertTrue(entry.translated())

    def test_no_text_is_translated_while_the_server_starts(self):
        """gettext() in a class body or a default keeps the language of the start."""
        apps = [path for path in BASE.iterdir() if (path / "__init__.py").exists() and path.name != "e2e"]
        found = []
        for path in sorted(source for app in apps for source in app.rglob("*.py")):
            if {"migrations", "tests"} & set(path.parts):
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            eager = {
                alias.asname or alias.name
                for node in ast.walk(tree)
                if isinstance(node, ast.ImportFrom) and node.module == "django.utils.translation"
                for alias in node.names
                if alias.name in {"gettext", "ngettext", "pgettext", "npgettext"}
            }
            found += [
                f"{path.relative_to(BASE)}:{node.lineno}"
                for node in _run_on_import(tree)
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in eager
            ]
        self.assertEqual(found, [])


def _run_on_import(node):
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            defaults = [*child.args.defaults, *filter(None, child.args.kw_defaults)]
            for part in [*defaults, *getattr(child, "decorator_list", [])]:
                yield from ast.walk(part)
        else:
            yield child
            yield from _run_on_import(child)


class PageLanguageTests(TestCase):
    def test_homepage_is_german(self):
        self.client.force_login(get_user_model().objects.create_user("reader", "reader@example.test", "pw"))
        page = self.client.get("/de/").content.decode()
        for german in ("Schon mit KI vertraut?", "Prompt schreiben oder verbessern", "Prompt-Vorlage finden", "Abmelden"):
            self.assertIn(german, page)
        for english in ("Already working with AI?", "Write or improve a prompt", "Find a prompt template", "Logout"):
            self.assertNotIn(english, page)

    def test_legal_pages_have_a_title_in_the_language_of_the_page(self):
        titles = {
            "legal-notice": ("Impressum", "Legal Notice"),
            "privacy": ("Datenschutzerklärung", "Privacy Policy"),
            "cookies": ("Cookie-Richtlinie", "Cookie Policy"),
            "terms": ("Nutzungsbedingungen", "Terms of Use"),
            "copyright": ("Urheberrecht &amp; Lizenzen", "Copyright &amp; Licenses"),
        }
        for page, (german, english) in titles.items():
            for language, title in (("de", german), ("en", english)):
                with self.subTest(page=page, language=language):
                    response = self.client.get(f"/{language}/legal/{page}/")
                    self.assertContains(response, f"<title>{title} – MentoroAI</title>")

    def test_missing_page_says_so_in_its_title(self):
        for language, title in (("de", "Seite nicht gefunden"), ("en", "Page not found")):
            with self.subTest(language=language):
                response = self.client.get(f"/{language}/no-such-page/")
                self.assertContains(response, f"<title>{title} – MentoroAI</title>", status_code=404)


class CompiledTranslationsCheckTests(SimpleTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        messages = Path(folder.name) / "de" / "LC_MESSAGES"
        messages.mkdir(parents=True)
        self.source, self.compiled = messages / "django.po", messages / "django.mo"
        self.source.touch()
        settings_override = override_settings(LOCALE_PATHS=[folder.name])
        settings_override.enable()
        self.addCleanup(settings_override.disable)

    def found(self):
        return [warning.id for warning in compiled_translations(None)]

    def test_missing_file_is_reported(self):
        self.assertEqual(self.found(), ["mentoroai.W001"])

    def test_file_older_than_its_source_is_reported(self):
        self.compiled.touch()
        os.utime(self.compiled, (1, 1))
        self.assertEqual(self.found(), ["mentoroai.W001"])

    def test_current_file_is_fine(self):
        self.compiled.touch()
        self.assertEqual(self.found(), [])


class CookieDialogTests(SimpleTestCase):
    def test_german_texts_say_du(self):
        config = (BASE / "static/js/klaro/config.js").read_text(encoding="utf-8")
        texts = re.findall(r"^ {8}(?: {8})?de: \{(.*?)^ {8}(?: {8})?\},", config, flags=re.MULTILINE | re.DOTALL)
        self.assertEqual(len(texts), 3)
        for text in texts:
            text = re.sub(r"//.*", "", text)
            self.assertNotRegex(text, r"(?i:\bihre?[nmrs]?\b)|\bSie\b")
