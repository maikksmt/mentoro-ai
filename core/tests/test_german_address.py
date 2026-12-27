"""
The German interface says "du" - on the website, in the Studio and in e-mails.

Legal pages are the exception: their wording is not the interface's to change.
"""
from __future__ import annotations

import re
from pathlib import Path

import allauth
import django
import polib
from django.conf import settings
from django.test import SimpleTestCase
from django.utils.translation import gettext, override

FORMAL = re.compile(r"\b(Sie|Ihr|Ihre[mnrs]?|Ihnen)\b")

#: "Sie" at the start of a sentence can also mean "they" or "it". These do.
THIRD_PERSON = {
    "Diese Fassung wurde eingereicht, bevor Prüfungen den genauen Inhalt festhielten. Sie muss",
    "Lehrtexte, die ein Thema von Grund auf erklären",
    "Es gibt noch keine Fassung auf %(language)s. Sie entsteht",
    "Hier stehen noch Texte oder Bilder aus einer Blaupause. Sie dürfen",
    "Überschreibe die markierten Beispieltexte. Sie sagen dir",
}

#: Describes a legal page and keeps its wording.
LEGAL = {"Datenschutzrichtlinie für MentoroAI"}

#: allauth features this site does not use.
UNUSED = ("mfa/", "templates/mfa/", "phone")


def _texts(entry: polib.POEntry) -> list[str]:
    return [entry.msgstr, *entry.msgstr_plural.values()]


class GermanAddressTests(SimpleTestCase):
    def test_own_texts_say_du(self):
        for path in sorted(Path(settings.BASE_DIR).glob("locale*/de/LC_MESSAGES/*.po")):
            for entry in polib.pofile(str(path)):
                if entry.obsolete or (
                    entry.occurrences
                    and all("legal/" in source for source, _line in entry.occurrences)
                ):
                    continue
                for text in _texts(entry):
                    if any(text.strip().startswith(start) for start in THIRD_PERSON | LEGAL):
                        continue
                    with self.subTest(file=path.name, msgid=entry.msgid):
                        self.assertNotRegex(text, FORMAL)

    def test_texts_of_installed_packages_say_du(self):
        catalogues = (
            Path(django.__file__).parent / "conf/locale/de/LC_MESSAGES/django.po",
            Path(allauth.__file__).parent / "locale/de/LC_MESSAGES/django.po",
        )
        for path in catalogues:
            for entry in polib.pofile(str(path)):
                if entry.msgid_plural or entry.msgctxt or all(
                    any(part in source for part in UNUSED) for source, _line in entry.occurrences
                ):
                    continue
                with self.subTest(package=path.parts[-5], msgid=entry.msgid), override("de"):
                    self.assertNotRegex(gettext(entry.msgid), FORMAL)
