"""The topic page "The History of Artificial Intelligence" (docs/AI_HISTORY.md)."""
from __future__ import annotations

import json
import re
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from django.conf import settings
from django.contrib.staticfiles import finders
from django.test import SimpleTestCase, TestCase
from django.utils import timezone, translation

from content.ai_history.chapters import CHAPTERS, CHAPTERS_BY_ID, RESEARCH_DATE
from content.ai_history.images import IMAGES, IMAGES_BY_ID
from content.ai_history.people import PROFILES, PROFILES_BY_ID
from content.ai_history.sources import KINDS, SOURCES, SOURCES_BY_ID
from content.ai_history.text import T
from content.ai_history.timeline import LINES, MILESTONES
from glossary.models import GlossaryTerm
from guides.models import Guide
from prompts.models import Prompt

TEXTS = Path(settings.BASE_DIR) / "templates" / "content" / "ai_history"
#: Public anchors. Changing one breaks links from outside.
CHAPTER_IDS = [
    "foundations", "new-field", "hopes-and-limits", "expert-systems",
    "learning-from-data", "deep-learning", "transformers", "generative-ai",
]
FRAGMENTS = ["intro", *CHAPTER_IDS, "conclusion"]


def fragment(language, name):
    return (TEXTS / "text" / language / f"{name}.html").read_text(encoding="utf-8")


def structure(text):
    """Elements and template tags in order; the wording is left out."""
    text = re.sub(r'(\{% turning) "[^"]*"', r"\1", text)
    return re.findall(r"<(?!/?strong)[^>]+>|\{%.*?%\}", text)


class AiHistoryContentTests(SimpleTestCase):
    def test_the_chapter_anchors_are_stable(self):
        self.assertEqual([chapter.id for chapter in CHAPTERS], CHAPTER_IDS)
        self.assertEqual([chapter.number for chapter in CHAPTERS], list(range(1, 9)))

    def test_both_languages_have_the_same_structure(self):
        for name in FRAGMENTS:
            with self.subTest(fragment=name):
                self.assertEqual(structure(fragment("de", name)), structure(fragment("en", name)))

    def test_both_languages_are_equally_detailed(self):
        for name in FRAGMENTS:
            german, english = (
                len(re.sub(r"<[^>]+>|\{%.*?%\}", " ", fragment(language, name)).split())
                for language in ("de", "en")
            )
            with self.subTest(fragment=name):
                self.assertLess(abs(german - english) / german, 0.25)

    def test_no_short_text_is_missing_in_a_language(self):
        for entry in (*CHAPTERS, *IMAGES, *PROFILES, *MILESTONES):
            for value in vars(entry).values():
                if isinstance(value, T):
                    with self.subTest(entry=entry):
                        self.assertTrue(value.de.strip() and value.en.strip())

    def test_german_addresses_the_reader_informally(self):
        texts = [fragment("de", name) for name in FRAGMENTS]
        for entry in (*CHAPTERS, *IMAGES, *PROFILES, *MILESTONES):
            texts += [value.de for value in vars(entry).values() if isinstance(value, T)]
        for text in texts:
            self.assertNotRegex(text, r"\b(Ihnen|Ihrer|Ihrem)\b")

    def test_every_source_is_cited_and_every_citation_has_a_source(self):
        cited = {source for entry in (*PROFILES, *MILESTONES) for source in entry.sources}
        graphics = " ".join(path.read_text(encoding="utf-8") for path in (TEXTS / "graphics").glob("*.html"))
        for text in (*(fragment("de", name) for name in FRAGMENTS), graphics):
            for tag in re.findall(r"\{% cite (.*?) %\}", text):
                cited |= set(re.findall(r'"([^"]+)"', tag))
        self.assertEqual(cited, set(SOURCES_BY_ID))

    def test_sources_are_complete(self):
        self.assertEqual(len(SOURCES), len(SOURCES_BY_ID))
        for source in SOURCES:
            with self.subTest(source=source.id):
                self.assertIn(source.chapter, CHAPTERS_BY_ID)
                self.assertIn(source.kind, KINDS)
                self.assertRegex(source.date, r"^(\d{4}(-\d\d){0,2})?$")
                self.assertLessEqual(source.date, RESEARCH_DATE)
                self.assertTrue(source.authors and source.title and source.published)
                self.assertTrue(source.url.startswith("https://"))

    def test_the_timeline_is_in_order_and_leads_into_the_chapters(self):
        self.assertTrue(20 <= len(MILESTONES) <= 35)
        years = [milestone.year[:4] for milestone in MILESTONES]
        self.assertEqual(years, sorted(years))
        self.assertEqual({milestone.line for milestone in MILESTONES}, set(LINES))
        self.assertEqual({milestone.chapter for milestone in MILESTONES}, set(CHAPTER_IDS))
        for milestone in MILESTONES:
            with self.subTest(milestone=milestone.title.en):
                self.assertTrue(milestone.sources)
                self.assertIn(f'id="{milestone.anchor}"', fragment("en", milestone.chapter))

    def test_every_picture_has_its_files_and_its_rights(self):
        for image in IMAGES:
            with self.subTest(image=image.id):
                extensions = ("webp",) if image.layout == "portrait" else ("webp", "avif")
                for width in image.widths:
                    for extension in extensions:
                        self.assertTrue(finders.find(image.path(width, extension)))
                self.assertEqual(image.widths[-1], image.width)
                self.assertTrue(image.creator and image.source_url.startswith("https://"))
                self.assertTrue(image.is_public_domain or image.licence_url)

    def test_the_documents_on_sources_and_pictures_are_up_to_date(self):
        path = Path(settings.BASE_DIR) / "scripts" / "document_ai_history.py"
        spec = spec_from_file_location("document_ai_history", path)
        module = module_from_spec(spec)
        spec.loader.exec_module(module)
        for target, document in module.DOCUMENTS.items():
            with self.subTest(document=target.name):
                self.assertTrue(
                    target.read_text(encoding="utf-8") == document(), "run scripts/document_ai_history.py"
                )

    def test_every_profile_and_picture_is_used(self):
        text = " ".join(fragment("de", name) for name in FRAGMENTS)
        profiles = {name for tag in re.findall(r"\{% people (.*?) %\}", text) for name in re.findall(r'"([^"]+)"', tag)}
        self.assertEqual(profiles, set(PROFILES_BY_ID))
        pictures = set(re.findall(r'\{% figure "([^"]+)"', text)) | {p.image for p in PROFILES if p.image}
        self.assertEqual(pictures | {"computer-room"}, set(IMAGES_BY_ID))


URLS = {"de": "/de/ai-history/", "en": "/en/ai-history/"}


class AiHistoryPageTests(TestCase):
    def setUp(self):
        self.addCleanup(translation.activate, translation.get_language())

    def _html(self, language):
        response = self.client.get(URLS[language])
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def test_both_languages_are_public(self):
        for language, title in (
            ("de", "Die Geschichte der künstlichen Intelligenz – Von den Fundamenten bis 2026"),
            ("en", "The History of Artificial Intelligence – From Its Foundations to 2026"),
        ):
            with self.subTest(language=language):
                html = self._html(language)
                self.assertRegex(html, rf"<title>\s*{title}")
                self.assertIn(f'<html lang="{language}"', html)
                self.assertEqual(html.count("<h1"), 1)

    def test_every_anchor_on_the_page_leads_somewhere(self):
        for language in URLS:
            html = self._html(language)
            ids = re.findall(r'\sid="([^"]+)"', html)
            self.assertEqual(len(ids), len(set(ids)), "an id occurs twice")
            for target in set(re.findall(r'href="#([^"]+)"', html)):
                with self.subTest(language=language, target=target):
                    self.assertIn(target, ids)

    def test_the_page_has_the_same_anchors_in_both_languages(self):
        anchors = [set(re.findall(r'\sid="([^"]+)"', self._html(language))) for language in URLS]
        self.assertEqual(*anchors)
        self.assertLessEqual(set(CHAPTER_IDS), anchors[0])

    def test_headings_never_skip_a_level(self):
        for language in URLS:
            main = self._html(language).split("<main", 1)[1].split("</main>", 1)[0]
            previous = 1
            for level in map(int, re.findall(r"<h([1-6])", main)):
                self.assertLessEqual(level, previous + 1)
                previous = level

    def test_every_picture_on_the_page_has_a_description_and_a_size(self):
        article = self._html("de").split('<article class="history">', 1)[1].split("</article>", 1)[0]
        pictures = re.findall(r"<img [^>]+>", article)
        self.assertEqual(len(pictures), len(IMAGES) + 4)  # and the four steps out of the noise
        for picture in pictures:
            with self.subTest(picture=picture[:80]):
                self.assertRegex(picture, r'alt="[^"]+"')
                self.assertRegex(picture, r'width="\d+" height="\d+"')
        self.assertEqual(sum("lazy" not in picture for picture in pictures), 1)

    def test_nothing_is_loaded_from_elsewhere(self):
        for language in URLS:
            article = self._html(language).split('<article class="history">', 1)[1].split("</article>", 1)[0]
            self.assertEqual(re.findall(r'(?:src|srcset)="(?:https?:)?//[^"]*', article), [])
            self.assertNotIn("<iframe", article)

    def test_switching_the_language_stays_on_the_page(self):
        for language, other in (("de", "en"), ("en", "de")):
            with self.subTest(to=other):
                option = re.search(rf'name="next" value="([^"]+)">\s*<button name="language" value="{other}"', self._html(language))
                self.assertEqual(option[1], URLS[other])
                response = self.client.post("/i18n/setlang/", {"language": other, "next": option[1]})
                self.assertRedirects(response, URLS[other])

    def test_metadata(self):
        for language, url in URLS.items():
            with self.subTest(language=language):
                html = self._html(language)
                base = settings.SITE_URL.rstrip("/")
                self.assertIn(f'<link rel="canonical" href="{base}{url}">', html)
                for code, target in URLS.items():
                    self.assertIn(f'hreflang="{code}" href="{base}{target}"', html)
                self.assertRegex(html, rf'og:image" content="[^"]+/img/ai-history/og-{language}[^"]*\.jpg"')
                data = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.DOTALL)[1])
                self.assertEqual(data["@type"], "WebPage")
                self.assertEqual(data["inLanguage"], language)
                self.assertEqual(len(data["hasPart"]), 8)
                for invented in ("author", "datePublished", "dateModified"):
                    self.assertNotIn(invented, data)
                self.assertNotIn('name="author"', html)

    def test_descriptions_differ_by_language(self):
        descriptions = [re.search(r'name="description" content="([^"]+)"', self._html(code))[1] for code in URLS]
        self.assertNotEqual(*descriptions)
        for description in descriptions:
            self.assertLessEqual(len(description), 170)

    def test_the_sitemap_of_each_language_lists_the_page_once(self):
        for language, url in URLS.items():
            xml = self.client.get(f"/{language}/sitemap.xml").content.decode()
            self.assertEqual(xml.count(f"{url}</loc>"), 1)

    def test_footer_and_home_page_lead_to_the_page(self):
        for language, url in URLS.items():
            html = self.client.get(f"/{language}/").content.decode()
            # Footer, first steps and section on the home page.
            self.assertEqual(html.count(f'href="{url}"'), 3)

    def test_only_existing_public_entries_are_linked(self):
        self.assertNotIn("Im Glossar:", self._html("de"))
        GlossaryTerm.objects.create(term="Perzeptron", slug="perzeptron", language="de", short_definition="x")
        for slug, status in (
            ("ki-machine-learning-deep-learning", "published"), ("was-ist-ein-neuronales-netz", "draft"),
        ):
            guide = Guide.objects.create(
                status=status, published_at=timezone.now() if status == "published" else None
            )
            guide.create_translation("de", title=f"Leitfaden {status}", slug=slug, intro="i", body="b")
        html = self._html("de")
        self.assertIn('<a href="/de/glossary/perzeptron/">Perzeptron</a>', html)
        self.assertIn(">Leitfaden published</a>", html)
        self.assertNotIn("Leitfaden draft", html)
        self.assertNotIn("Perzeptron</a>", self._html("en").split('id="new-field"')[1].split("</section>")[0])

    def test_the_page_is_no_editorial_content(self):
        self._html("de")
        self.assertFalse(Guide.objects.exists() or Prompt.objects.exists() or GlossaryTerm.objects.exists())

    def test_the_page_needs_few_queries(self):
        self._html("en")
        # Glossary terms, guides, and what the frame of every page asks the cache.
        with self.assertNumQueries(3):
            self._html("en")
