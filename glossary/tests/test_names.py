from django.test import SimpleTestCase

from glossary.names import (
    OTHER,
    letter_of,
    names_of,
    requested_letter,
    sort_key,
    topic_key,
    topic_name,
)


class AlphabetTests(SimpleTestCase):
    def test_order_of_a_german_dictionary(self):
        terms = ["Zero-Shot", "Überwachtes Lernen", "Trainingsdaten", "EU AI Act", "edge AI", "Ähnlichkeit", "Agent", "Unüberwacht"]
        self.assertEqual(
            sorted(terms, key=sort_key),
            ["Agent", "Ähnlichkeit", "edge AI", "EU AI Act", "Trainingsdaten", "Überwachtes Lernen", "Unüberwacht", "Zero-Shot"],
        )

    def test_letter(self):
        for term, letter in {
            "Überwacht": "U", "élan": "E", "token": "T", "3D-Modell": OTHER, "(KI) Agent": "K", "Ωmega": OTHER, "": OTHER,
        }.items():
            with self.subTest(term=term):
                self.assertEqual(letter_of(term), letter)

    def test_letter_from_an_address(self):
        for value, letter in {"u": "U", "Ü": "U", "0-9": OTHER, "": "", "AB": "", "5": "", "<": ""}.items():
            with self.subTest(value=value):
                self.assertEqual(requested_letter(value), letter)


class NameTests(SimpleTestCase):
    def test_names(self):
        for term, names in {
            "Token": ("Token",),
            "Large Language Model (LLM)": ("Large Language Model (LLM)", "Large Language Model", "LLM"),
            "GPU / TPU": ("GPU / TPU", "GPU", "TPU"),
            # Which kind of token, not another name for it.
            "Token (NLP)": ("Token (NLP)", "Token"),
        }.items():
            with self.subTest(term=term):
                self.assertEqual(names_of(term), names)

    def test_one_topic_in_two_spellings(self):
        self.assertEqual(topic_name("10. Trends & Konzepte"), "Trends & Konzepte")
        self.assertEqual(topic_key("10. Trends & Konzepte"), topic_key("Trends & Konzepte"))
        self.assertEqual(topic_key("Überblick"), "uberblick")
        self.assertEqual(topic_key(""), "")
