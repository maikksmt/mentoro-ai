"""
A small synthetic Studio for the evaluations of the editorial skills.

Everything is invented for the tests, except that the tools carry real names.
Runs in a database named *_e2e only (see e2e/settings.py). The password of all
people is the one of e2e/demo_data.py. Extra people:

``mentoro-ai``     "Mentoro AI", business admin like the real account: could approve and publish
``mentoro-autor``  "Mentoro AI" with the role Author
``normal``         no role (from the demo data)
"""
import uuid

from django.contrib.auth import get_user_model

from catalog.models import Category, Tool
from core.editorial_actions import EditorialAction
from e2e.demo_data import _content, _person, _steps, _texts
from e2e.demo_data import create as demo
from glossary.models import GlossaryTerm
from guides.models import Guide, GuideSection
from prompts.models import Prompt
from usecases.models import UseCase

CATEGORIES = (
    ("Recherche & Analyse", "Research & analysis"), ("Dokumente & Wissen", "Documents & knowledge"),
    ("Lernen & Bildung", "Learning & education"), ("Haushalt & Alltag", "Everyday life"),
    ("Finanzen", "Finance"), ("Audio & Sprache", "Audio & voice"), ("Allgemeine Chat-Assistenten", "General chat assistants"),
)
TOOLS = (  # name, vendor, website, categories, DE, EN
    ("Gemini Notebook", "Google", "https://notebook.google/", (0, 1), "Beantwortet Fragen zu deinen eigenen Dokumenten mit Fundstellen.", "Answers questions about your own documents with references."),
    ("Speechify", "Speechify Inc.", "https://speechify.com/", (5,), "Liest Texte, Webseiten und PDFs mit synthetischer Stimme vor.", "Reads texts, web pages and PDFs aloud with a synthetic voice."),
    ("LanguageTool", "LanguageTooler GmbH", "https://languagetool.org/", (1,), "Prüft Rechtschreibung, Grammatik und Stil.", "Checks spelling, grammar and style."),
)
TERMS = (  # group key, DE, EN
    ("token", ("Token", "Grundlagen", "Ein Token ist ein Textstück, mit dem ein Sprachmodell rechnet."), ("Token", "Basics", "A token is a piece of text a language model works with.")),
    ("kontextfenster", ("Kontextfenster", "Grundlagen", "Das Kontextfenster ist die Textmenge, die ein Modell auf einmal berücksichtigt."), ("Context window", "Basics", "The context window is the amount of text a model considers at once.")),
    ("rag", ("Retrieval-Augmented Generation (RAG)", "Modelle & Architekturen", "RAG ist ein Verfahren, bei dem ein Modell vor der Antwort passende Dokumente heraussucht."), ("Retrieval-augmented generation (RAG)", "Models & architectures", "RAG is a method in which a model looks up matching documents before it answers.")),
)
SECTIONS = (
    ("Dein erstes Notizbuch", "Your first notebook", "<p>Lege ein Notizbuch an, füge zwei bis fünf Dokumente hinzu und stelle eine Frage, deren Antwort du schon kennst.</p>", "<p>Create a notebook, add two to five documents and ask a question you already know the answer to.</p>"),
    ("PDFs zusammenfassen", "Summarise PDFs", "<p>Bitte um eine Zusammenfassung in fünf Sätzen mit Fundstelle zu jeder Aussage.</p>", "<p>Ask for a summary in five sentences with a reference for every statement.</p>"),
    ("Antworten an der Quelle prüfen", "Check answers against the source", "<p>Die Nummern in einer Antwort führen zur Textstelle. Lies auch den Satz davor und danach.</p>", "<p>The numbers in an answer lead to the passage. Read the sentences before and after it as well.</p>"),
)


def create():
    demo()
    claude = _person("mentoro-ai", "Mentoro", "AI", "Admin")
    _person("mentoro-autor", "Mentoro", "AI", "Author")
    other = get_user_model().objects.get(username="autor")
    online = ((EditorialAction.SUBMIT_FOR_REVIEW, claude), (EditorialAction.APPROVE, claude), (EditorialAction.PUBLISH, claude))

    categories = []
    for german, english in CATEGORIES:
        category = Category.objects.create()
        _texts(category, de={"name": german, "slug": f"k-{category.pk}"}, en={"name": english, "slug": f"c-{category.pk}"})
        categories.append(category)
    tools = {}
    for name, vendor, website, numbers, german, english in TOOLS:
        tool = Tool.objects.create(slug=name.lower().replace(" ", "-"), vendor=vendor, website=website,
                                   language_support=["de", "en"], pricing_model="subscription", free_tier=True)
        tool.categories.set([categories[number] for number in numbers])
        _texts(tool, de={"name": name, "short_description": f"<p>{german}</p>"}, en={"name": name, "short_description": f"<p>{english}</p>"})
        tools[name] = tool
    for slug, german, english in TERMS:
        group = uuid.uuid4()
        for language, (term, topic, short) in (("de", german), ("en", english)):
            GlossaryTerm.objects.create(term=term, slug=slug if language == "de" else term.lower().split(" (")[0].replace(" ", "-"),
                                        language=language, translation_group=group, short_definition=short, category=topic)

    def notebook(guide):
        guide.tools.set([tools["Gemini Notebook"]])
        guide.categories.set(categories[:2])
        for order, (de, en, de_body, en_body) in enumerate(SECTIONS):
            _texts(GuideSection.objects.create(guide=guide, order=order), de={"title": de, "body": de_body}, en={"title": en, "body": en_body})

    _steps(_content(
        Guide, claude, notebook,
        de={"title": "Gemini Notebook (früher NotebookLM): Eigene Dokumente befragen und verstehen", "slug": "gemini-notebook-notebooklm-anleitung",
            "intro": "<p>Mit Gemini Notebook stellst du Fragen an deine eigenen Dokumente und siehst zu jeder Antwort die Textstelle.</p>"},
        en={"title": "Gemini Notebook (Formerly NotebookLM): Question and Understand Your Own Documents", "slug": "gemini-notebook-notebooklm-guide",
            "intro": "<p>With Gemini Notebook you put questions to your own documents and see the passage behind every answer.</p>"},
    ), *online)

    def summary(prompt):
        prompt.tools.set([tools["Gemini Notebook"]])
        prompt.tags.add("Zusammenfassung", "Recherche")

    _steps(_content(
        Prompt, claude, summary,
        de={"title": "Fasse einen langen Text mit Fundstellen zusammen", "slug": "langen-text-zusammenfassen-mit-fundstellen",
            "intro": "<p>Du hast einen langen Bericht und wenig Zeit. Die Vorlage liefert eine kurze Fassung mit Fundstellen.</p>",
            "body": "<p>Fasse den beigefügten Text in {{anzahl}} Sätzen für {{leser}} zusammen. Nenne zu jeder Aussage die Seite.</p>",
            "outro": "<p>Schlage drei Fundstellen selbst nach.</p>"},
        en={"title": "Summarize a Long Text with References", "slug": "summarize-a-long-text-with-references",
            "intro": "<p>You have a long report and little time. The template gives you a short version with references.</p>",
            "body": "<p>Summarize the attached text in {{number}} sentences for {{readers}}. Give the page for every statement.</p>",
            "outro": "<p>Look up three references yourself.</p>"},
    ), *online)

    def checklist(case):
        case.tools.set([tools["Gemini Notebook"]])
        case.categories.set([categories[1]])

    _steps(_content(
        UseCase, claude, checklist,
        de={"title": "Eine unübersichtliche Anleitung mit KI in eine Checkliste verwandeln", "slug": "anleitung-mit-ki-in-checkliste-verwandeln",
            "intro": "<p>Die KI zieht nur die Arbeitsschritte heraus und nennt zu jedem die Seite.</p>",
            "body": "<h3>Ausgangssituation</h3><p>Eine zwölfseitige Anleitung, erfunden für dieses Beispiel.</p>"},
        en={"title": "Turn a Confusing Manual into a Checklist with AI", "slug": "turn-a-manual-into-a-checklist-with-ai",
            "intro": "<p>AI pulls out only the steps and gives the page for each one.</p>",
            "body": "<h3>Starting point</h3><p>A twelve-page manual, invented for this example.</p>"},
    ), *online)

    # An interrupted transfer: the German text was saved, the English one not.
    _content(UseCase, claude, lambda case: case.categories.set([categories[3]]),
             de={"title": "Eine Packliste für den Wanderurlaub mit KI erstellen", "slug": "packliste-wanderurlaub-mit-ki",
                 "intro": "<p>Aus Dauer, Wetter und Unterkunft entsteht eine Packliste.</p>", "body": "<h3>Ausgangssituation</h3><p>Fünf Tage Hüttentour.</p>"})
    # Somebody else's draft already has the address a test wants to use.
    _content(UseCase, other, de={"title": "Ausgaben sortieren", "slug": "haushaltsbuch-mit-ki-auswerten",
                                 "intro": "<p>Notizen.</p>", "body": "<p>Notizen.</p>"})
