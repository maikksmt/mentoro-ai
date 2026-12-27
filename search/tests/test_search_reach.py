"""
What a visitor may type and still find the right thing.

The counterpart to the adapter tests: complete searches with the words people
actually use - parts of names, other spellings, typing errors, questions - and
content that is not in a title, intro or body.
"""
from datetime import timedelta
from unittest import skipUnless

from django.db import connection
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from catalog.models import Category, Tool
from core.live_structure import build_live_structure
from glossary.models import GlossaryTerm
from guides.models import Guide, GuideSection
from prompts.models import Prompt
from search.query import normalize_search_query
from search.services import search_site
from search.spelling import correct_query
from search.templatetags.search_extras import mark_words
from search.tests.editorial_fixtures import (
    ADAPTER_SPECS,
    edit_without_publishing,
    make_author,
    publish,
)

SPECS = {spec.name: spec for spec in ADAPTER_SPECS}


@skipUnless(connection.vendor == "postgresql", "full-text search needs PostgreSQL")
class SearchReachTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.author = make_author("reach-editor")
        cls.chatgpt = cls.make_tool("chatgpt", "ChatGPT", "Ein Assistent für Texte.")
        cls.midjourney = cls.make_tool("midjourney", "Midjourney", "Erzeugt Bilder.")

    @staticmethod
    def make_tool(slug, name, short="", *, published_at=None):
        tool = Tool.objects.create(slug=slug, published_at=published_at or timezone.now())
        tool.create_translation("de", name=name, short_description=short, long_description="")
        return tool

    def make(self, kind, slug, **values):
        return publish(
            SPECS[kind], author=self.author, translations={"de": {"slug": slug, **values}}
        )

    def republish_structure(self, obj):
        obj.live_structure = build_live_structure(obj, updated_at=timezone.now())
        obj.save()

    def search(self, text):
        return search_site(raw_query=text, language_code="de")

    def titles(self, text):
        return [result.title for result in self.search(text).results]


class SpellingTests(SearchReachTestCase):
    def test_a_part_of_a_name_or_another_spelling_finds_it(self):
        for text in ("chat", "gpt", "GPT", "chatgpt", "chat gpt", "Chat-GPT", "chatg"):
            with self.subTest(text=text):
                self.assertEqual(self.titles(text), ["ChatGPT"])

    def test_the_tool_itself_comes_before_content_about_it(self):
        self.make(
            "guide", "chat-guide", title="Chat mit Dokumenten: so gelingt es Schritt für Schritt",
            intro="Chat, Chat und noch einmal Chat.",
        )
        self.assertEqual(self.titles("chat")[0], "ChatGPT")

    def test_a_short_word_inside_another_one_is_not_a_hit(self):
        self.make("guide", "fragen", title="Fragen stellen")
        self.assertEqual(self.titles("rag"), [])

    def test_a_part_of_a_compound_word_is_found_in_a_title(self):
        self.make("guide", "assistenten", title="Schreibassistenten nutzen")
        self.assertEqual(self.titles("assistenten")[0], "Schreibassistenten nutzen")

    def test_a_typing_error_is_corrected_and_named(self):
        for text in ("Midjurney", "midjorney", "chatgtp", "chat gtp"):
            with self.subTest(text=text):
                response = self.search(text)
                self.assertTrue(response.is_corrected)
                self.assertEqual(response.query.value, text)
                self.assertEqual(len(response.results), 1)

    def test_a_correction_never_reveals_unpublished_names(self):
        self.make_tool("geheim", "Geheimprojekt", published_at=timezone.now() + timedelta(days=9))
        guide = self.make("guide", "offen", title="Offener Titel")
        edit_without_publishing(guide, language_code="de", title="Verschwiegenheit")
        for text in ("Geheimprojekd", "Verschwigenheit"):
            with self.subTest(text=text):
                response = self.search(text)
                self.assertFalse(response.is_corrected)
                self.assertTrue(response.is_empty)

    def test_quotes_and_exclusions_are_taken_literally(self):
        for text in ('"chat"', '"Midjurney"', "chat -texte"):
            with self.subTest(text=text):
                response = self.search(text)
                self.assertTrue(response.is_empty)
                self.assertEqual(response.answered_query, response.query)

    def test_signs_with_a_meaning_in_tsquery_are_harmless(self):
        for text in ("chat & | !", "chat:*", "(chat", "chat' OR 1=1", "%_\\", "<-> chat", "''"):
            with self.subTest(text=text):
                self.search(text)


class QuestionTests(SearchReachTestCase):
    def test_a_title_counts_more_than_a_category(self):
        category = Category.objects.create()
        category.create_translation("de", name="Bilder", slug="bilder")
        category.tools.add(self.make_tool("otter", "Otter"))
        self.make("guide", "bilder", title="Bilder mit KI erzeugen")
        self.assertEqual(self.titles("KI Bilder erstellen")[0], "Bilder mit KI erzeugen")

    def test_email_is_found_however_it_is_written(self):
        self.make("guide", "post", title="Schreiben", body="<p>Eine E-Mail an den Kunden.</p>")
        for text in ("email", "Emails", "e-mail", "e mail"):
            with self.subTest(text=text):
                self.assertEqual(self.titles(text), ["Schreiben"])

    def test_an_exclusion_leaves_out_what_the_word_would_find(self):
        self.make("guide", "chat", title="Texte im Chatfenster")
        self.make("guide", "ohne", title="Texte ohne Hilfe")
        self.assertEqual(self.titles("texte -chat"), ["Texte ohne Hilfe"])

    def test_any_word_is_enough_when_nothing_has_them_all(self):
        response = self.search("Bilder Quastenflosser")
        self.assertTrue(response.answered_query.any_word)
        self.assertEqual([r.title for r in response.results], ["Midjourney"])

    def test_all_words_are_required_while_something_has_them_all(self):
        self.make_tool("beides", "Beides", "Texte und Bilder.")
        response = self.search("Texte Bilder")
        self.assertFalse(response.answered_query.any_word)
        self.assertEqual([r.title for r in response.results], ["Beides"])


class PublishedContentTests(SearchReachTestCase):
    def make_guide_with_section(self, **section):
        guide = self.make("guide", "abschnitte", title="Langer Leitfaden")
        row = GuideSection.objects.create(guide=guide, order=1)
        row.create_translation("de", **section)
        return guide, row

    def test_guide_sections_are_searched_and_quoted(self):
        guide, _ = self.make_guide_with_section(
            title="Vorbereitung", body="<p>Hier steht das Wort Zitronenfalter.</p>"
        )
        self.republish_structure(guide)
        response = self.search("Zitronenfalter")
        self.assertEqual([r.title for r in response.results], ["Langer Leitfaden"])
        self.assertIn("Zitronenfalter", response.results[0].summary)

    def test_an_unpublished_section_edit_is_not_found(self):
        guide, section = self.make_guide_with_section(title="Vorbereitung", body="Alt")
        self.republish_structure(guide)
        section.set_current_language("de")
        section.body = "Entwurfswort"
        section.save()
        added = GuideSection.objects.create(guide=guide, order=2)
        added.create_translation("de", title="Zusatzwort", body="")
        self.assertEqual(self.titles("Entwurfswort"), [])
        self.assertEqual(self.titles("Zusatzwort"), [])

    def test_a_section_in_another_language_is_not_found(self):
        guide, section = self.make_guide_with_section(title="Vorbereitung", body="")
        section.create_translation("en", title="Butterfly", body="")
        self.republish_structure(guide)
        self.assertEqual(self.titles("Butterfly"), [])

    def test_content_from_before_the_snapshot_is_searched_as_shown(self):
        guide, _ = self.make_guide_with_section(title="Altbestand", body="")
        Guide.objects.filter(pk=guide.pk).update(live_structure=None)
        self.assertEqual(self.titles("Altbestand"), ["Langer Leitfaden"])

    def test_linked_tools_and_categories_lead_to_a_guide(self):
        guide = self.make("guide", "verknuepft", title="Neutraler Leitfaden")
        guide.tools.add(self.midjourney)
        category = Category.objects.create()
        category.create_translation("de", name="Bildungswesen", slug="bildungswesen")
        guide.categories.add(category)
        self.assertNotIn("Neutraler Leitfaden", self.titles("Midjourney"))

        self.republish_structure(guide)
        self.assertEqual(self.titles("Midjourney"), ["Midjourney", "Neutraler Leitfaden"])
        self.assertIn("Neutraler Leitfaden", self.titles("Bildungswesen"))

        Tool.objects.filter(pk=self.midjourney.pk).update(
            published_at=timezone.now() + timedelta(days=9)
        )
        self.assertEqual(self.titles("Midjourney"), [])

    def test_prompt_tags_are_searched_once_published(self):
        prompt = self.make("prompt", "getaggt", title="Neutraler Prompt")
        prompt.tags.add("Stadtplanung")
        self.assertEqual(self.titles("Stadtplanung"), [])
        self.republish_structure(prompt)
        self.assertEqual(self.titles("Stadtplanung"), ["Neutraler Prompt"])

        Prompt.objects.filter(pk=prompt.pk).update(live_structure=None)
        self.assertEqual(self.titles("Stadtplanung"), ["Neutraler Prompt"])


class GlossaryTests(SearchReachTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        for language, term, text in (
            ("de", "Token", "Kleinste Einheit eines Textes."),
            ("de", "Kontextfenster", "Wie viele Token ein Modell überblickt."),
            ("en", "Embedding", "A list of numbers."),
        ):
            GlossaryTerm.objects.create(
                term=term, slug=term.lower(), language=language, short_definition=text
            )

    def test_the_named_term_comes_first_and_is_not_a_result(self):
        response = self.search("Token")
        self.assertEqual([m.term for m in response.glossary], ["Token", "Kontextfenster"])
        self.assertEqual([m.is_named for m in response.glossary], [True, False])
        self.assertEqual(response.total_count, 0)
        self.assertFalse(response.is_empty)
        self.assertEqual(response.glossary[0].url, "/de/glossary/token/")

    def test_a_term_that_only_begins_with_the_query_does_not_come_first(self):
        GlossaryTerm.objects.create(
            term="Chatbot", slug="chatbot", language="de", short_definition="Ein Programm."
        )
        response = self.search("chat")
        self.assertEqual([m.term for m in response.glossary], ["Chatbot"])
        self.assertFalse(response.names_glossary_term)
        self.assertTrue(self.search("Token").names_glossary_term)

    def test_letters_inside_a_term_or_words_of_a_definition_are_no_explanation(self):
        GlossaryTerm.objects.create(
            term="Halluzination", slug="halluzination", language="de", short_definition="Erfundenes."
        )
        self.assertTrue(self.search("Nation").is_empty)
        page = self.client.get("/de/search/", {"q": "Einheit"})
        self.assertNotContains(page, "wird im Glossar erklärt")
        self.assertContains(page, 'href="/de/glossary/token/"')

    def test_terms_stay_in_their_language(self):
        self.assertTrue(self.search("Embedding").is_empty)

    def test_the_page_explains_the_term_and_escapes_the_query(self):
        page = self.client.get("/de/search/", {"q": "Token"})
        self.assertContains(page, 'href="/de/glossary/token/"')
        page = self.client.get("/de/search/", {"q": "<b>Token</b> x&type=1"})
        self.assertNotContains(page, "<b>Token</b>")


class PageTests(SearchReachTestCase):
    def test_a_correction_is_announced(self):
        page = self.client.get("/de/search/", {"q": "Midjurney"})
        self.assertContains(page, "„Midjurney“")
        self.assertContains(page, "„Midjourney“")

    def test_type_links_keep_the_typed_query(self):
        page = self.client.get("/de/search/", {"q": "chat & gpt"})
        self.assertContains(page, "?q=chat%20%26%20gpt&amp;type=tool")


class MarkWordsTests(SimpleTestCase):
    def mark(self, text, query):
        return str(mark_words(text, normalize_search_query(query)))

    def test_marks_the_beginning_of_words_only(self):
        self.assertEqual(self.mark("Chat im Webchat", "chat"), "<mark>Chat</mark> im Webchat")

    def test_text_stays_text(self):
        self.assertEqual(
            self.mark("<script>chat</script>", "chat"),
            "&lt;script&gt;<mark>chat</mark>&lt;/script&gt;",
        )

    def test_short_words_of_a_question_are_not_marked(self):
        self.assertEqual(self.mark("was ist ein Prompt", "ist ein prompt"), "was ist ein <mark>Prompt</mark>")


class CorrectQueryTests(SimpleTestCase):
    def correct(self, text, *vocabulary):
        corrected = correct_query(normalize_search_query(text), frozenset(vocabulary))
        return corrected and corrected.value

    def test_only_the_wrong_word_is_replaced(self):
        self.assertEqual(self.correct("Bilder Midjurney", "Midjourney", "Bilder"), "Bilder Midjourney")

    def test_another_ending_is_not_a_mistake(self):
        self.assertIsNone(self.correct("Prompt", "Prompts"))

    def test_a_different_word_is_not_a_mistake(self):
        for text, known in (
            ("Klasse", "lassen"), ("Schatz", "Chat"), ("Gemein", "Gemini"), ("Motion", "Notion"),
            ("Nation", "Notion"),
        ):
            with self.subTest(text=text):
                self.assertIsNone(self.correct(text, known))

    def test_letters_missing_added_wrong_or_swapped(self):
        for text, known in (
            ("gemni", "Gemini"), ("tonken", "Token"), ("Perplexety", "Perplexity"),
            ("chatgtp", "ChatGPT"), ("halusination", "Halluzination"),
        ):
            with self.subTest(text=text):
                self.assertEqual(self.correct(text, known), known)

    def test_short_words_and_long_questions_are_left_alone(self):
        self.assertIsNone(self.correct("gtp", "GPT4"))
        self.assertIsNone(self.correct("wie geht das mit Midjurney", "Midjourney"))
