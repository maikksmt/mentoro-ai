"""
What visitors find: an invented but realistic website in German and English.

Added to the demo data so that the public pages can be tried and measured with
different amounts of content: long and short texts, tables, code, images, every
blueprint, enough entries for a second page. Written by a person of its own, so
the lists of the other demo authors stay as they are.
"""
import uuid
from html import escape

from django.contrib.contenttypes.models import ContentType
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction

from catalog.models import Category, PricingTier, Tool
from compare.models import Comparison, ComparisonToolEntry
from core.editorial_actions import EditorialAction
from core.richtext.blueprints import BLUEPRINTS, blueprint_html
from e2e.demo_data import _content, _person, _steps, _texts
from glossary.models import GlossaryTerm
from guides.models import Guide, GuideItem, GuideSection
from prompts.models import Prompt
from usecases.models import UseCase

DIAGRAM = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 480" width="960" height="480">
<rect width="960" height="480" fill="#e9f1f6"/><g fill="#fff" stroke="#1f6f9f" stroke-width="4">
<rect x="60" y="170" width="220" height="140" rx="14"/><rect x="370" y="170" width="220" height="140" rx="14"/>
<rect x="680" y="170" width="220" height="140" rx="14"/></g>
<g fill="none" stroke="#1f6f9f" stroke-width="6"><path d="M290 240h66m-18-14 18 14-18 14"/><path d="M600 240h66m-18-14 18 14-18 14"/></g>
<g font-family="sans-serif" font-size="34" font-weight="700" fill="#14364a" text-anchor="middle">
<text x="170" y="252">1</text><text x="480" y="252">2</text><text x="790" y="252">3</text></g></svg>"""

TABLE = {
    "de": ("<table><thead><tr><th>Baustein</th><th>Frage dahinter</th><th>Beispiel</th></tr></thead><tbody>"
           "<tr><td>Ziel</td><td>Was soll am Ende vorliegen?</td><td>Eine E-Mail mit höchstens 120 Wörtern</td></tr>"
           "<tr><td>Kontext</td><td>Was muss das Modell wissen?</td><td>Kundin wartet seit zwei Wochen auf Ersatz</td></tr>"
           "<tr><td>Format</td><td>Wie soll es aussehen?</td><td>Betreff, drei Absätze, freundliche Grußformel</td></tr>"
           "<tr><td>Grenzen</td><td>Was darf nicht vorkommen?</td><td>Keine Zusage eines Liefertermins</td></tr></tbody></table>"),
    "en": ("<table><thead><tr><th>Part</th><th>Question behind it</th><th>Example</th></tr></thead><tbody>"
           "<tr><td>Goal</td><td>What should exist at the end?</td><td>An email of 120 words at most</td></tr>"
           "<tr><td>Context</td><td>What does the model need to know?</td><td>The customer has waited two weeks</td></tr>"
           "<tr><td>Format</td><td>What should it look like?</td><td>Subject line, three paragraphs, friendly close</td></tr>"
           "</tbody></table>"),
}
CODE = ("<pre><code>Rolle: Du bist Redakteurin für ein Kundenmagazin.\nZiel: Fasse den Text in fünf Sätzen zusammen.\n"
        "Format: Fließtext, keine Aufzählung, kein Fazit am Ende, keine Superlative und keine Werbesprache.\n</code></pre>")

# Examples in which every space and blank line matters. e2e/readers.js compares
# what the copy button yields with them.
EXAMPLES = {
    "python": (
        'def greet(name):\n    text = """Hallo,\n\n  eingerückt   mit Abständen\n"""\n\n\n'
        '    if name != "":\n        return text + name\n    return text\n'
    ),
    "yaml": "model:\n  name: test\n  prompt: |\n    Zeile eins\n\n      Zeile drei\n  tags:\n    - a\n    - b\n",
    "shell": "for f in *.txt; do\n\tgrep -c \"a  b\" \"$f\" \\\n\t  && echo '<ok>'\ndone\n",
}
# Texts that already carry ids: later ones, repeated ones, one of the page and
# one with characters that a link has to encode.
MARKED_TEXT = (
    '<p>Zu den <a href="#preise">Preisen</a> und <a href="#%C3%BCber-uns">über uns</a>.</p>'
    '<h2>Preise</h2><p>Erster Text.</p>'
    '<h2 id="preise">Kosten im Überblick</h2><p>Zweiter Text.</p>'
    '<h2 id="über-uns">Über uns</h2><p>Dritter Text.</p>'
    '<h2 id="preise">Noch einmal Preise</h2><p>Vierter Text.</p>'
    '<h2 id="toast-container">Hinweise</h2>'
)

SECTIONS = (
    ("Was ein Sprachmodell kann und was nicht", "What a language model can and cannot do",
     ("<p>Ein Sprachmodell setzt Text fort. Es wählt Wort für Wort, was nach allem bisher Geschriebenen wahrscheinlich ist. "
     "Deshalb klingt es sicher, auch wenn der Inhalt nicht stimmt.</p><h3>Gut geeignet</h3><ul><li>Texte kürzen, umformulieren und "
     "übersetzen</li><li>Ideen sammeln und ordnen</li><li>Entwürfe schreiben, die du danach prüfst</li></ul><h3>Mit Vorsicht</h3>"
     "<ul><li>Zahlen, Daten und Zitate</li><li>Rechtliche und medizinische Fragen</li></ul>")),
    ("Ein Werkzeug auswählen", "Choose a tool",
     ("<p>Für den Anfang reicht ein kostenloser Tarif. Wichtiger als der Name ist, dass du regelmäßig damit arbeitest. "
     "Eine Gegenüberstellung findest du in den <a href='/de/compare/'>Vergleichen</a>.</p>")),
    ("Die erste Anfrage schreiben", "Write your first request",
     "<p>Eine gute Anfrage besteht aus vier Bausteinen. Du brauchst nicht immer alle, aber sie helfen, wenn eine Antwort "
     "nicht passt.</p>" + TABLE["de"] + "<p>Als vollständige Anfrage sieht das so aus:</p>" + CODE),
    ("Antworten prüfen", "Check the answers",
     ("<p>Lies jede Antwort so, als käme sie von einer neuen Kollegin: wohlwollend, aber aufmerksam.</p><blockquote><p>Wer die "
     "Antwort nicht beurteilen kann, sollte sie nicht weitergeben.</p></blockquote><ol><li>Stimmen Namen und Zahlen?</li>"
     "<li>Fehlt etwas Wichtiges?</li><li>Passt der Ton?</li></ol>")),
    ("Daten schützen", "Protect your data",
     ("<p>Gib keine personenbezogenen Daten ein, solange du nicht weißt, wie der Anbieter sie verarbeitet. Ersetze Namen durch "
     "Platzhalter und lösche Kundennummern.</p>")),
    ("Dranbleiben", "Keep going",
     ("<p>Nimm dir eine Aufgabe vor, die jede Woche wiederkommt. Nach drei Wochen merkst du, was dir die KI abnimmt und "
     "was du lieber selbst machst.</p>")),
)

GUIDES = (
    ("KI im Büroalltag: fünf Aufgaben, die du sofort abgeben kannst", "AI at the office: five tasks to hand over today"),
    ("Bilder mit KI erzeugen", "Create images with AI"),
    ("Datenschutz bei KI-Werkzeugen verstehen", "Understand privacy in AI tools"),
    ("Mit KI recherchieren und Quellen prüfen", "Research with AI and check sources"),
    ("Eigene Assistenten einrichten, ohne zu programmieren", "Set up your own assistant without code"),
)
PROMPTS = (
    ("E-Mail in drei Sätzen zusammenfassen", "Summarise an email in three sentences"),
    ("Blogartikel gliedern", "Outline a blog article"),
    ("Kritisches Feedback zu einem Text einholen", "Ask for critical feedback on a text"),
    ("Lernplan für eine Prüfung erstellen", "Create a study plan for an exam"),
    ("Excel-Formel erklären lassen", "Have a spreadsheet formula explained"),
    ("Besprechung vorbereiten", "Prepare a meeting"),
    ("Produkttext in drei Tonlagen schreiben", "Write a product text in three tones"),
) + tuple((f"Schreibübung {number}: Perspektive wechseln", f"Writing exercise {number}: change the perspective")
          for number in range(1, 12))
USECASES = (
    ("Protokolle in einer Kanzlei schreiben", "Write minutes at a law firm", "Kanzleien", "Law firms"),
    ("Unterricht differenzieren", "Differentiate lessons", "Lehrkräfte", "Teachers"),
    ("Bewerbungen sichten, ohne Menschen zu übersehen", "Screen applications without overlooking people",
     "Personalabteilungen kleiner Unternehmen", "HR in small companies"),
)
TERMS = (
    ("Agent", "Agent", "Programm, das mit einem Sprachmodell mehrere Schritte selbst plant und ausführt.", "Anwendung"),
    ("Bias", "Bias", "Verzerrung in Daten oder Modellen, die einzelne Gruppen systematisch benachteiligt.", "Ethik"),
    ("Chatbot", "Chatbot", "Programm, mit dem man in natürlicher Sprache schreibt.", "Anwendung"),
    ("Deep Learning", "Deep learning", "Maschinelles Lernen mit vielschichtigen neuronalen Netzen.", "Grundlagen"),
    ("Embedding", "Embedding", "Zahlenreihe, die die Bedeutung eines Textes beschreibt.", "Technik"),
    ("Feinabstimmung", "Fine-tuning", "Nachtraining eines Modells mit eigenen Beispielen.", "Technik"),
    ("Generative KI", "Generative AI", "Systeme, die Texte, Bilder, Ton oder Code erzeugen.", "Grundlagen"),
    ("Inferenz", "Inference", "Anwendung eines fertig trainierten Modells auf eine neue Eingabe.", "Technik"),
    ("Kontextfenster", "Context window", "Menge an Text, die ein Modell auf einmal berücksichtigen kann.", "Grundlagen"),
    ("Multimodal", "Multimodal", "Verarbeitet mehrere Arten von Eingaben, etwa Text und Bild.", "Grundlagen"),
    ("Neuronales Netz", "Neural network", "Rechenmodell, das lose dem Gehirn nachempfunden ist.", "Grundlagen"),
    ("RAG", "RAG", "Verfahren, bei dem ein Modell vor der Antwort in eigenen Dokumenten nachschlägt.", "Technik"),
    ("Temperatur", "Temperature", "Einstellung, die bestimmt, wie überraschend Antworten ausfallen.", "Technik"),
    ("Token", "Token", "Kleinster Textbaustein, mit dem ein Modell rechnet.", "Grundlagen"),
)
TOOL_TEXT = {
    "ChatGPT": "Vielseitiger Assistent für Texte, Ideen, Analyse und einfache Programmieraufgaben.",
    "Claude": "Assistent mit großer Stärke bei langen Dokumenten und sorgfältigem Schreiben.",
    "Gemini": "Assistent, der sich eng mit Gmail, Docs und der Suche verbindet.",
    "Midjourney": "Erzeugt Bilder aus kurzen Beschreibungen, mit eigenem, oft malerischem Stil.",
    "DeepL": "Übersetzt Texte und ganze Dokumente und schlägt Formulierungen vor.",
    "Perplexity": "Beantwortet Fragen mit Quellenangaben, die du anklicken und prüfen kannst.",
}


def _slug(text, language):
    from django.utils.text import slugify

    return f"{slugify(text)[:60]}-{language}".replace("--", "-")


def _both(german, english, intro, body, body_en=None, **extra):
    return {
        "de": {"title": german, "slug": _slug(german, "de"), "intro": f"<p>{intro}</p>", "body": body,
               **{name: values[0] for name, values in extra.items()}},
        "en": {"title": english, "slug": _slug(english, "en"),
               "intro": "<p>A practical introduction with examples you can follow right away.</p>",
               "body": body_en or body, **{name: values[1] for name, values in extra.items()}},
    }


@transaction.atomic
def create():
    writer = _person("redaktion", "Mara", "Lindner", "Author")
    reviewer = _person("lektorat", "Jonas", "Weiß", "Editor")
    online = (
        (EditorialAction.SUBMIT_FOR_REVIEW, writer), (EditorialAction.APPROVE, reviewer), (EditorialAction.PUBLISH, writer),
    )
    image = default_storage.url(default_storage.save("tinymce/ablauf.svg", ContentFile(DIAGRAM.encode())))
    figure = f'<p><img src="{image}" alt="Drei Schritte: anfragen, prüfen, überarbeiten" width="960" height="480"></p>'
    tools = _tools()

    def starter_sections(guide):
        guide.tools.set(tools[:3])
        guide.is_starter = True
        guide.save()
        kind = ContentType.objects.get_for_model(Tool)
        for number, (german, english, body) in enumerate(SECTIONS):
            section = GuideSection.objects.create(guide=guide, order=number)
            _texts(section, de={"title": german, "body": body + (figure if number == 3 else "")},
                   en={"title": english, "body": f"<p>Take it one step at a time.</p>{TABLE['en'] if number == 2 else ''}"})
            for order, tool in enumerate(tools[:3] if number == 1 else ()):
                item = GuideItem.objects.create(section=section, kind="tool", order=order, content_type=kind, object_id=tool.pk)
                _texts(item, de={"title": str(tool), "teaser": f"<p>{TOOL_TEXT.get(str(tool), '')}</p>"},
                       en={"title": str(tool), "teaser": "<p>A good place to start.</p>"})

    _steps(_content(Guide, writer, starter_sections, **_both(
        "KI verstehen und nutzen: der Einstieg", "Understand and use AI: start here",
        "Du hast noch nie mit KI gearbeitet? Hier lernst du in sechs Abschnitten, was sie kann, wie du fragst und worauf du achtest.",
        "<p>Plane etwa eine halbe Stunde ein. Du kannst jederzeit aufhören und später an derselben Stelle weiterlesen.</p>",
        "<p>Plan about half an hour. You can stop at any time and continue later.</p>",
    )), *online)

    for number, (german, english) in enumerate(GUIDES):
        body = "".join(f"<h2>{title}</h2>{text}" for title, _english, text in SECTIONS[number % 3:number % 3 + 3]) + figure
        _steps(_content(Guide, writer, lambda guide: guide.tools.set(tools[:3]), **_both(
            german, english, "Schritt für Schritt, mit Beispielen aus der Praxis und ohne Vorkenntnisse.", body,
            "<h2>Before you start</h2><p>Pick one task you do every week.</p>" + TABLE["en"],
        )), *online)

    marked = MARKED_TEXT + "".join(f"<h2>{name}</h2><pre>{escape(code)}</pre>" for name, code in EXAMPLES.items())
    _steps(_content(Guide, writer, **_both(
        "Sprungmarken und Codebeispiele", "Anchors and code samples", "Zum Prüfen der Darstellung.", marked,
    )), *online)

    # Every blueprint as visitors see it. Their example texts are replaced by
    # finished ones, because the workflow refuses to publish the examples.
    blocks = {language: "".join(f"<h2>{key}</h2>{finished(key, language, image)}" for key in
                                (blueprint.key for blueprint in BLUEPRINTS)) for language in ("de", "en")}
    _steps(_content(Guide, writer, **_both(
        "Alle Gestaltungsblöcke im Einsatz", "All layout blocks in use", "Zum Prüfen der Darstellung.",
        blocks["de"], blocks["en"],
    )), *online)

    for number, (german, english) in enumerate(PROMPTS):
        body = (f"<p>Du bist Expertin für klare Sprache. {german}.</p><p>Beachte dabei:</p><ul><li>Zielgruppe: [Zielgruppe]</li>"
                "<li>Länge: höchstens [Anzahl] Wörter</li><li>Ton: freundlich und sachlich</li></ul><p>Stelle zuerst "
                "Rückfragen, wenn dir Angaben fehlen.</p><p>Text:<br>[Text einfügen]</p>")
        _steps(_content(Prompt, writer, lambda prompt: prompt.tools.set(tools[:4]), **_both(
            german, english, "Ersetze die Angaben in eckigen Klammern, bevor du den Prompt abschickst.", body,
            "<p>You are an expert in plain language.</p><ul><li>Audience: [audience]</li><li>Length: [number] words</li></ul>",
            outro=("<h2>So passt du ihn an</h2><p>Ändere zuerst den Ton, dann die Länge.</p>", "<p>Adapt the tone first.</p>"),
        )), *online)
    for german, english, persona, persona_en in USECASES:
        _steps(_content(UseCase, writer, lambda usecase: usecase.tools.set(tools[:3]), **_both(
            german, english, "Ausgangslage, Vorgehen und Ergebnis aus einem Projekt mit vier Personen.",
            "<h2>Ausgangslage</h2><p>Zwei Stunden Nacharbeit nach jeder Besprechung.</p><h2>Vorgehen</h2>" + CODE
            + "<h2>Ergebnis</h2><p>Die Nacharbeit dauert noch zwanzig Minuten. Geprüft wird weiterhin von Hand.</p>",
            persona=(persona, persona_en),
        )), *online)

    for german, english, chosen in (
        ("Bildgeneratoren für Einsteiger", "Image generators for beginners", tools[3:4] + tools[7:9]),
        ("Recherche mit Quellen: Perplexity oder ChatGPT?", "Research with sources: Perplexity or ChatGPT?", [tools[5], tools[0]]),
        ("Vier Schreibassistenten im Test", "Four writing assistants tested", tools[:3] + tools[6:7]),
    ):
        def entries(comparison, chosen=chosen):
            for position, tool in enumerate(chosen):
                entry = ComparisonToolEntry.objects.create(comparison=comparison, tool=tool, position=position)
                longer = "" if position else " Auch lange Vorlagen bleiben beim Umschreiben vollständig erhalten."
                _texts(entry, de={
                    "label": ("Der Allrounder", "Für lange Texte", "Für Google-Nutzer", "Für Teams")[position],
                    "summary": f"<p>{TOOL_TEXT.get(str(tool), 'Solide Ergebnisse bei wiederkehrenden Aufgaben.')}{longer}</p>",
                    "pros": "<ul><li>Schneller Einstieg</li><li>Gute Ergebnisse auf Deutsch</li>"
                            + ("<li>Große Auswahl an Vorlagen und Erweiterungen</li>" if not position else "") + "</ul>",
                    "cons": "<ul><li>Limit im kostenlosen Tarif</li></ul>",
                    "special": "<p>Datenverarbeitung lässt sich in den Einstellungen begrenzen.</p>" if position == 1 else "",
                }, en={"label": "All-rounder", "summary": "<p>Solid results.</p>", "pros": "<ul><li>Easy start</li></ul>",
                       "cons": "<ul><li>Limits in the free plan</li></ul>", "special": ""})
        _steps(_content(Comparison, writer, entries, **_both(
            german, english, "Gleiche Aufgaben, gleiche Vorlagen: So schneiden die Werkzeuge im Alltag ab.",
            "<h2>So haben wir getestet</h2><p>Drei Aufgaben aus dem Büroalltag, jeweils dreimal wiederholt.</p>",
        )), *online)

    for german, english, definition, category in TERMS:
        group = uuid.uuid4()
        for language, term, text in (("de", german, definition), ("en", english, "A short explanation in plain words.")):
            GlossaryTerm.objects.create(
                term=term, slug=_slug(term, "")[:-1], language=language, translation_group=group, short_definition=text,
                long_definition=f"<p>{definition}</p><p>Im Alltag begegnet dir der Begriff vor allem in Einstellungen und Preislisten.</p>",
                category=category,
            )


def finished(key, language, image):
    """The blueprint with real words in place of its examples."""
    from html.parser import HTMLParser

    words = {"de": "Ein fertiger Satz, wie ihn Leserinnen und Leser sehen.", "en": "A finished sentence as readers see it."}[language]
    from django.utils import translation
    from django.utils.translation import gettext

    from core.richtext.blueprints import LABELS

    with translation.override(language):
        labels = {gettext(label) for label in LABELS}
    out = []

    class Rewriter(HTMLParser):
        def handle_starttag(self, tag, attrs):
            values = dict(attrs)
            if tag == "img":
                values.update(src=image, alt="Drei Schritte nacheinander")
            out.append(f"<{tag}" + "".join(f' {name}="{value}"' for name, value in values.items()) + ">")

        def handle_endtag(self, tag):
            out.append(f"</{tag}>")

        def handle_data(self, data):
            text = data.strip()
            out.append(data if not text or text in labels or len(text) < 3 else words if len(text) > 25 else "Kurzer Titel")

    Rewriter().feed(blueprint_html(key, language))
    return "".join(out)


def _tools():
    """The tools of the demo catalogue, completed, and some more."""
    tools = {str(tool): tool for tool in Tool.objects.language("de")}
    categories = list(Category.objects.order_by("pk"))
    for number, name in enumerate(("Suno", "Grammarly", "GitHub Copilot", "Mistral Le Chat", "Adobe Firefly", "NotebookLM",
                                   "Zapier AI", "Otter")):
        tool = Tool.objects.create(
            slug=name.lower().replace(" ", "-"), vendor=name.split()[0], website="https://example.com",
            language_support=["de", "en", "fr", "es", "it"][:number % 5 + 1], free_tier=number % 2 == 0,
            pricing_model=("subscription", "freemium", "free")[number % 3], rating=f"{3.5 + number % 3 / 2:.1f}",
        )
        tool.categories.set({categories[number % 3], categories[(number + 1) % 3]})
        _texts(tool, de={"name": name, "short_description": f"<p>{name} hilft bei einer klar umrissenen Aufgabe und lässt sich "
                                                            "ohne Einarbeitung ausprobieren.</p>",
                         "long_description": "<p>Einrichtung in wenigen Minuten.</p>"},
               en={"name": name, "short_description": f"<p>{name} helps with one clearly defined task.</p>"})
        PricingTier.objects.create(tool=tool)
        tools[name] = tool
    for name, text in TOOL_TEXT.items():
        tool = tools[name]
        tool.is_featured = name in ("ChatGPT", "Claude", "DeepL", "Perplexity")
        tool.save()
        tool.translations.filter(language_code="de").update(
            short_description=f"<p>{text}</p>",
            long_description=f"<p>{text}</p><h3>Typische Aufgaben</h3><ul><li>Texte entwerfen und kürzen</li><li>Fragen zu Dokumenten "
                             "beantworten</li></ul><h3>Worauf du achten solltest</h3><p>Prüfe Fakten und Zahlen immer selbst.</p>",
        )
    return [tools[name] for name in ("ChatGPT", "Claude", "Gemini", "Midjourney", "DeepL", "Perplexity", "Notion AI", "Canva",
                                     "Runway")]
