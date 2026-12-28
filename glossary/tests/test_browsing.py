"""Search, letters, topics and their combinations on the glossary page."""
import uuid
from datetime import timedelta

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone, translation

from glossary.models import GlossaryTerm
from guides.models import Guide

TERMS = (
    # term, short, long, topic
    ("Token (NLP)", "Kleinste Einheit für Sprachmodelle.", "<p>Ein <strong>Textbaustein</strong>.</p>", "Sprache"),
    ("Tokenisierung", "Zerlegung von Text.", "", "Sprache"),
    ("Security-Token", "Beweis einer Anmeldung.", "", "Technik"),
    ("Kontextfenster", "Wie viele Token ein Modell auf einmal nutzt.", "", "Sprache"),
    ("Embedding", "Text als Vektor.", "<p>Jedes Token wird zu Zahlen.</p>", "10. Technik"),
    ("Large Language Model (LLM)", "Großes Sprachmodell.", "<ul><li>Beispiel</li></ul>", "Sprache"),
    ("Überwachtes Lernen", "Lernen mit Beispielen.", "", "Lernen"),
    ("Halluzination", "Erfundene Aussage.", "", ""),
    ("3D-Generierung", "Räumliche Modelle.", "", "Technik"),
)


def create(term, short="d", long="", category="", language="de", **extra):
    slug = extra.pop("slug", None) or uuid.uuid5(uuid.NAMESPACE_URL, term).hex[:12]
    return GlossaryTerm.objects.create(
        term=term, slug=slug, short_definition=short, long_definition=long, category=category, language=language, **extra
    )


class GlossaryTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        for row in TERMS:
            create(*row)
        create("Token", "Smallest unit.", category="Language", language="en", slug="token")

    def tearDown(self):
        translation.activate("en")
        super().tearDown()

    def page(self, update=False, **params):
        headers = {"HX-Request": "true"} if update else {}
        response = self.client.get("/de/glossary/", params, headers=headers)
        self.assertEqual(response.status_code, 200)
        return response

    def found(self, **params):
        return [term.term for term in self.page(**params).context["terms"]]


class SearchTests(GlossaryTestCase):
    def test_order(self):
        """The term, its beginning, a part of it, the definitions."""
        self.assertEqual(self.found(q="token"), [
            "Token (NLP)", "Tokenisierung", "Security-Token", "Kontextfenster", "Embedding",
        ])

    def test_ways_to_type_a_term(self):
        for query, term in {
            "TOKEN": "Token (NLP)", "llm": "Large Language Model (LLM)", "language model": "Large Language Model (LLM)",
            "fenster": "Kontextfenster", "kontext fenster": "Kontextfenster", "überwachtes": "Überwachtes Lernen",
            "ueberwachtes lernen": "Überwachtes Lernen", "uberwachtes": "Überwachtes Lernen",
            "beispielen lernen": "Überwachtes Lernen", "halluzinaton": "Halluzination", "3d": "3D-Generierung",
            "ha": "Halluzination", "textbaustein": "Token (NLP)",
        }.items():
            with self.subTest(query=query):
                self.assertEqual(self.found(q=query)[:1], [term])

    def test_a_topic_finds_its_terms(self):
        self.assertIn("3D-Generierung", self.found(q="Technik"))

    def test_html_is_no_text(self):
        for query in ("strong", "li", "ul"):
            with self.subTest(query=query):
                self.assertEqual(self.found(q=query), [])

    def test_one_letter_of_a_query_finds_nothing_by_itself(self):
        self.assertEqual(self.found(q="e-mail"), [])

    def test_any_word_is_said_to_be_only_that(self):
        response = self.page(q="Halluzination Quastenflosser")
        self.assertEqual([term.term for term in response.context["terms"]], ["Halluzination"])
        self.assertTrue(response.context["glossary"].answer.answered_query.any_word)

    def test_what_was_found_in_the_explanation_is_shown(self):
        response = self.page(q="Textbaustein")
        self.assertContains(response, "<mark>Textbaustein</mark>", html=True)
        self.assertNotContains(response, "&lt;strong")

    def test_odd_input(self):
        for query in ("x", "%", "\x00", "'\"><script>alert(1)</script>", "a" * 500, "(((", "-token", "& | !", "ß"):
            for update in (False, True):
                with self.subTest(query=query, update=update):
                    self.assertNotContains(self.page(update=update, q=query), "<script>alert(1)")

    def test_no_language_mixes_with_another(self):
        self.assertNotIn("Token", self.found(q="token"))
        response = self.client.get("/en/glossary/", {"q": "token"})
        self.assertEqual([term.term for term in response.context["terms"]], ["Token"])


class FilterTests(GlossaryTestCase):
    def test_alphabetical_with_umlauts_and_digits(self):
        self.assertEqual(self.found()[0], "3D-Generierung")
        self.assertEqual(self.found()[-1], "Überwachtes Lernen")
        self.assertEqual(self.found(letter="U"), ["Überwachtes Lernen"])
        self.assertEqual(self.found(letter="0-9"), ["3D-Generierung"])

    def test_letters_without_a_term_are_no_links(self):
        response = self.page()
        self.assertContains(response, 'href="/de/glossary/?letter=U"')
        self.assertNotContains(response, 'href="/de/glossary/?letter=Z"')
        # Only the English one begins with it.
        create("Zebra", language="en")
        self.assertNotContains(self.page(), 'href="/de/glossary/?letter=Z"')

    def test_the_current_letter_is_marked(self):
        response = self.page(letter="T")
        self.assertContains(response, 'href="/de/glossary/?letter=T" aria-current="true"')
        # The language menu in the header marks its own entry.
        self.assertEqual(response.content.decode().split("</header>", 1)[1].count('aria-current="true"'), 1)

    def test_topic_in_two_spellings(self):
        self.assertEqual(self.found(category="technik"), ["3D-Generierung", "Embedding", "Security-Token"])
        topics = {topic.name: topic.count for topic in self.page().context["glossary"].topics}
        self.assertEqual(topics, {"Lernen": 1, "Sprache": 4, "Technik": 3})

    def test_everything_together(self):
        self.assertEqual(self.found(q="token", category="sprache"), ["Token (NLP)", "Tokenisierung", "Kontextfenster"])
        self.assertEqual(self.found(q="token", category="sprache", letter="K"), ["Kontextfenster"])
        self.assertEqual(self.found(q="token", category="lernen"), [])

    def test_a_letter_keeps_search_and_topic(self):
        self.assertContains(
            self.page(q="token", category="sprache"), 'href="/de/glossary/?q=token&amp;category=sprache&amp;letter=K"'
        )

    def test_unknown_values_are_ignored(self):
        self.assertEqual(len(self.found(category="gibt-es-nicht", letter="ABC")), len(TERMS))

    def test_ways_out_of_an_empty_result(self):
        response = self.page(q="Halluzination", category="technik")
        self.assertContains(response, 'href="/de/glossary/?q=Halluzination"')
        self.assertContains(response, 'href="/de/search/?q=Halluzination"')

    def test_pages_keep_the_filters(self):
        GlossaryTerm.objects.bulk_create(
            GlossaryTerm(term=f"Reihe {n:03}", slug=f"reihe-{n}", short_definition="d", category="Viele", language="de")
            for n in range(60)
        )
        response = self.page(q="reihe", category="viele", letter="R")
        self.assertEqual(len(response.context["terms"]), 50)
        for part in ("q=reihe", "category=viele", "letter=R", "page=2"):
            self.assertRegex(response.content.decode(), rf'href="\?[^"]*{part}')
        self.assertEqual(len(self.page(q="reihe", category="viele", letter="R", page="2").context["terms"]), 10)


class UpdateTests(GlossaryTestCase):
    def test_the_same_results_as_the_whole_page(self):
        for params in ({"q": "token"}, {"category": "technik"}, {"q": "zzz"}, {}):
            with self.subTest(params=params):
                page, update = self.page(**params), self.page(update=True, **params)
                self.assertEqual(
                    [term.pk for term in page.context["terms"]], [term.pk for term in update.context["terms"]]
                )
                self.assertNotContains(update, "<html")
                self.assertContains(update, 'id="glossary-status" hx-swap-oob')
                self.assertNotContains(page, "hx-swap-oob")

    def test_the_address_follows_without_empty_values(self):
        self.assertEqual(self.page(update=True, q="token", category="")["HX-Replace-Url"], "/de/glossary/?q=token")
        self.assertEqual(self.page(update=True, q="")["HX-Replace-Url"], "/de/glossary/")

    def test_caches_keep_page_and_part_apart(self):
        self.assertIn("HX-Request", self.page()["Vary"])

    def test_going_back_gets_the_whole_page(self):
        response = self.client.get("/de/glossary/", headers={"HX-Request": "true", "HX-History-Restore-Request": "true"})
        self.assertContains(response, "<html")


class CostTests(GlossaryTestCase):
    def test_queries_do_not_grow_with_the_glossary(self):
        def queries(**params):
            with CaptureQueriesContext(connection) as captured:
                self.page(**params)
            own = [query for query in captured if "glossary_glossaryterm" in query["sql"]]
            self.assertEqual(len(own), self.expected)

        for self.expected, params in ((2, {}), (2, {"letter": "T"}), (2, {"category": "technik"}), (4, {"q": "token"})):
            with self.subTest(params=params, terms="few"):
                queries(**params)
        GlossaryTerm.objects.bulk_create(
            GlossaryTerm(term=f"Token {n}", slug=f"token-{n}", short_definition="d", language="de") for n in range(300)
        )
        for self.expected, params in ((2, {}), (3, {"q": "token"})):
            with self.subTest(params=params, terms="many"):
                queries(**params)

    def test_the_list_does_not_load_explanations(self):
        for term in self.page().context["terms"]:
            self.assertIn("long_definition", term.get_deferred_fields())


class DetailTests(GlossaryTestCase):
    def detail(self, term, **extra):
        response = self.client.get(f"/de/glossary/{term.slug}/", **extra)
        self.assertEqual(response.status_code, 200)
        return response

    def test_only_a_definition(self):
        """No empty heading, no topic, nothing suggested without a reason."""
        response = self.detail(GlossaryTerm.objects.get(term="Halluzination"))
        self.assertContains(response, "Erfundene Aussage.")
        for part in ("detail-body", 'id="related-terms"', 'id="more-about-term"', "detail-meta"):
            self.assertNotContains(response, part)

    def test_formatted_explanation(self):
        term = create("Alles", long="<h2>Teil</h2><p>H<sub>2</sub>O</p><table><tbody><tr><td>1</td></tr></tbody></table>"
                                    "<script>alert(1)</script>")
        response = self.detail(term)
        self.assertContains(response, "<sub>2</sub>")
        self.assertContains(response, "<table")
        self.assertNotContains(response, "alert(1)</script>")

    def test_back_to_the_list_as_it_was(self):
        term = GlossaryTerm.objects.get(term="Halluzination")
        referrer = "http://testserver/de/glossary/?q=hallu&page=2"
        self.assertEqual(self.detail(term, HTTP_REFERER=referrer).context["back_url"], "/de/glossary/?q=hallu&page=2")
        for other in ("https://example.org/de/glossary/?q=x", "http://testserver/de/guides/?q=x", "javascript:alert(1)", "//x"):
            self.assertEqual(self.detail(term, HTTP_REFERER=other).context["back_url"], "/de/glossary/")

    def test_description_for_search_engines(self):
        term = create("Lang", "Kurz & gut.", "<p>Ein <b>Satz</b>.</p><ul><li>Eins</li><li>Zwei</li></ul>" + "<p>Wort Wort</p>" * 60)
        seo = self.detail(term).context["seo"]
        self.assertLessEqual(len(seo.description), 160)
        self.assertNotIn("<", seo.description)
        self.assertNotIn("EinsZwei", seo.description)
        self.assertEqual(seo.json_ld["@type"], "DefinedTerm")
        self.assertEqual(seo.json_ld["description"], "Kurz & gut.")

    def test_only_a_linked_translation_is_an_alternate(self):
        german = create("Modell", slug="modell")
        create("Model", slug="modell", language="en")
        codes = {row.lang for row in self.detail(german).context["seo"].alternates}
        self.assertEqual(codes, {"de", "x-default"})

    def test_the_language_switch_knows_terms_with_the_same_address(self):
        german = create("Modell", slug="modell")
        self.assertContains(self.detail(german), 'name="next" value="/en/glossary/"')
        english = create("Model", slug="modell", language="en")
        self.assertContains(self.detail(german), 'name="next" value="/en/glossary/modell/"')
        # The English term belongs to another German one.
        create("Vorbild", slug="vorbild", translation_group=english.translation_group)
        self.assertNotContains(self.detail(german), 'name="next" value="/en/glossary/modell/"')


class RelatedTests(TestCase):
    def tearDown(self):
        translation.activate("en")
        super().tearDown()

    def related(self, term):
        return [other.term for other in self.client.get(f"/de/glossary/{term.slug}/").context["related_terms"]]

    def test_terms_that_use_each_other(self):
        attention = create("Attention")
        create("NLP")
        transformer = create("Transformer", "Ein Netz.", "<p>Beruht auf <b>Attention</b>.</p>", "Netze")
        create("Netz", category="Netze")
        create("Attention", language="en", slug="attention-en")
        self.assertEqual(self.related(transformer), ["Attention", "Netz"])
        self.assertEqual(self.related(attention), ["Transformer"])

    def test_no_reason_no_suggestion(self):
        term = create("Attention", "Gewichtet.", category="Netze")
        create("Transformer", "Ein Netz.", '<p><a href="/attention/">Mehr</a>, Attentionen-Salat</p>', "Netze")
        self.assertEqual(self.related(term), [])

    def test_an_everyday_word_is_no_reference(self):
        create("Modell")
        for number in range(8):
            create(f"Begriff {number}", "Ein Modell.")
        term = create("Attention", "Teil eines Modells.")
        self.assertEqual(self.related(term), [])

    def test_published_pages_that_name_the_term(self):
        term = create("Attention")
        for title, status in (("Attention verstehen", Guide.STATUS_PUBLISHED), ("Attention geheim", Guide.STATUS_DRAFT)):
            guide = Guide.objects.create(status=status, published_at=timezone.now() - timedelta(days=1))
            guide.create_translation("de", title=title, slug=title.lower().replace(" ", "-"), intro="i", body="b")
        pages = self.client.get(f"/de/glossary/{term.slug}/").context["pages"]
        self.assertEqual([page["title"] for page in pages], ["Attention verstehen"])

    def test_chapter_of_the_history_of_ai(self):
        from content.ai_history.chapters import CHAPTERS

        chapter = next(chapter for chapter in CHAPTERS if chapter.glossary)
        term = create("Aus der Geschichte", slug=chapter.glossary[0][0])
        self.assertContains(self.client.get(f"/de/glossary/{term.slug}/"), f"#{chapter.id}")
