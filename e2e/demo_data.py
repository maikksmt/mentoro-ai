"""
Invented people and content for the browser tests and for trying the Studio.

Everybody's password is ``studio-test-1``. The people: ``neu`` (author without
content), ``autor``, ``editor``, ``admin2``, ``super`` and ``normal`` (no role).
"""
import uuid

from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.contenttypes.models import ContentType
from django.db import connection, transaction

from catalog.models import Category, PricingTier, Tool
from compare.models import Comparison, ComparisonToolEntry
from core.editorial_actions import EditorialAction
from core.editorial_content import creating
from core.editorial_workflow import perform, workflow_token
from glossary.models import GlossaryTerm
from guides.models import Guide, GuideItem, GuideSection
from prompts.models import Prompt
from usecases.models import UseCase

PASSWORD = "studio-test-1"

BODY = (
    "<h2>Worum es geht</h2><p>Ein guter Prompt nennt Ziel, Kontext und Format. Dieser Abschnitt zeigt, wie du das "
    "in drei Schritten umsetzt.</p><ul><li>Ziel benennen</li><li>Kontext geben</li><li>Format festlegen</li></ul>"
    "<p>Danach prüfst du das Ergebnis und verfeinerst.</p>"
)
LONG_TITLE = (
    "Ein außergewöhnlich langer Titel, der zeigt, wie sich Donaudampfschifffahrtsgesellschaftskapitänsmützen und "
    "ähnliche Wortungetüme in Listen, Kopfzeilen und auf kleinen Displays verhalten"
)


def _person(name, first, last, group=None, **flags):
    user = get_user_model().objects.create_user(
        name, f"{name}@example.test", PASSWORD, first_name=first, last_name=last, **flags
    )
    if group:
        user.groups.add(Group.objects.get_or_create(name=group)[0])
    EmailAddress.objects.create(user=user, email=user.email, verified=True, primary=True)
    return user


def _texts(obj, **languages):
    rows = type(obj)._parler_meta.root_model.objects
    for language, values in languages.items():
        rows.create(master=obj, language_code=language, **values)
    obj._translations_cache.clear()


def _content(model, author, children=None, **languages):
    with creating(model, actor=author) as session:
        session.obj.save()
        _texts(session.obj, **languages)
        if children:
            children(session.obj)
    return model.objects.get(pk=session.obj.pk)


def _steps(obj, *steps):
    for action, person, *note in steps:
        obj = perform(obj, action, actor=person, token=workflow_token(obj), note="".join(note))
    return obj


@transaction.atomic
def create():
    if not connection.settings_dict["NAME"].endswith("_e2e"):
        raise RuntimeError("Demo data belongs in a database named *_e2e.")

    _person("neu", "Nora", "Neu", "Author")
    author = _person("autor", "Alex", "Autor", "Author")
    editor = _person("editor", "Eda", "Editor", "Editor")
    admin = _person("admin2", "Ada", "Admin", "Admin", is_staff=True)
    _person("super", "Sam", "Super", is_staff=True, is_superuser=True)
    _person("normal", "Nils", "Normal")

    submit = (EditorialAction.SUBMIT_FOR_REVIEW, author)
    approve = (EditorialAction.APPROVE, editor)
    publish = (EditorialAction.PUBLISH, author)

    categories, tools = _catalogue()

    def guide_parts(guide):
        guide.tools.set(tools[:3])
        guide.categories.set(categories[:1])
        titles = (("Ziel klären", "Clarify the goal"), ("Ersten Entwurf schreiben", "Write a first draft"),
                  ("Ergebnis prüfen", "Check the result"))
        for number, (german, english) in enumerate(titles):
            section = GuideSection.objects.create(guide=guide, order=number)
            _texts(section, de={"title": german, "body": "<p>Beschreibe zuerst, was am Ende vorliegen soll.</p>"},
                   en={"title": english, "body": "<p>First describe the result you need.</p>"})
            item = GuideItem.objects.create(
                section=section, kind="tool", order=0,
                content_type=ContentType.objects.get_for_model(Tool), object_id=tools[number].pk,
            )
            _texts(item, de={"title": f"{tools[number]} ausprobieren", "teaser": "<p>Zum Einstieg.</p>"})

    guide = _content(
        Guide, author, guide_parts,
        de={"title": "Besser prompten in drei Schritten", "slug": "besser-prompten",
            "intro": "<p>So bekommst du verlässliche Ergebnisse.</p>", "body": BODY},
        en={"title": "Better prompts in three steps", "slug": "better-prompts",
            "intro": "<p>Get reliable results.</p>", "body": "<p>A good prompt names goal, context and format.</p>"},
    )
    _steps(guide, submit, approve, publish)

    def prompt_parts(prompt):
        prompt.tools.set(tools[:2])
        prompt.tags.add("E-Mail", "Marketing")

    _steps(_content(Prompt, author, prompt_parts, de={
        "title": "Newsletter-Betreffzeilen entwickeln", "slug": "newsletter-betreff",
        "intro": "<p>Zehn Varianten in einem Durchgang.</p>",
        "body": "<p>Schreibe zehn Betreffzeilen für …</p>", "outro": "<p>Passe den Ton an.</p>",
    }), submit)
    _steps(
        _content(Prompt, author, prompt_parts, de={
            "title": "Protokoll in Aufgaben umwandeln", "slug": "protokoll-aufgaben",
            "intro": "<p>Aus Notizen wird eine Liste.</p>", "body": "<p>Wandle das Protokoll in Aufgaben um.</p>",
        }),
        submit,
        (EditorialAction.REQUEST_REWORK, editor, ("Bitte ergänze ein Beispiel für das Eingabeformat.\n"
                                                 "Der Titel verspricht mehr, als der Prompt leistet.")),
    )
    _steps(_content(
        UseCase, author, lambda usecase: usecase.tools.set(tools[:2]),
        de={"title": "Kundenanfragen vorsortieren", "slug": "kundenanfragen", "persona": "Support-Teams",
            "intro": "<p>Weniger Handarbeit im Postfach.</p>", "body": BODY},
        en={"title": "Triage customer requests", "slug": "triage-requests", "persona": "Support teams",
            "intro": "", "body": ""},
    ), submit, approve)

    def entries(comparison):
        for position, tool in enumerate(tools[:3]):
            entry = ComparisonToolEntry.objects.create(comparison=comparison, tool=tool, position=position)
            _texts(entry, de={
                "label": f"{tool} im Alltag", "summary": "<p>Vielseitig und schnell.</p>",
                "pros": "<ul><li>Gute Texte</li></ul>", "cons": "<ul><li>Limit im freien Tarif</li></ul>", "special": "",
            })

    comparison = _content(Comparison, author, entries, de={
        "title": "ChatGPT, Claude und Gemini im Vergleich", "slug": "chatgpt-claude-gemini",
        "intro": "<p>Drei Assistenten, ein Alltagstest.</p>", "body": BODY,
    })
    _steps(comparison, submit, approve, publish)

    _content(Guide, author, de={"title": LONG_TITLE, "slug": "langer-titel", "intro": "", "body": ""})
    for number in range(1, 27):
        _content(Prompt, author, en={"title": f"Prompt idea {number:02d}", "slug": f"prompt-idea-{number}",
                                     "intro": "<p>Short idea.</p>", "body": "<p>Write …</p>"})
    own = _content(Guide, editor, de={"title": "KI im Unterricht einsetzen", "slug": "ki-im-unterricht",
                                      "intro": "<p>Für Lehrkräfte.</p>", "body": BODY})
    _steps(own, (EditorialAction.SUBMIT_FOR_REVIEW, editor))
    _content(UseCase, admin, de={"title": "Angebote schneller schreiben", "slug": "angebote",
                                 "persona": "Selbstständige", "intro": "<p>Von der Anfrage zum Angebot.</p>",
                                 "body": BODY})
    _glossary()


def _catalogue():
    categories = []
    for number, (german, english) in enumerate((
        ("Text und Schreiben", "Writing"), ("Bild und Design", "Images and design"), ("Automatisierung", "Automation"),
    )):
        category = Category.objects.create()
        _texts(category, de={"name": german, "slug": f"kategorie-{number}"},
               en={"name": english, "slug": f"category-{number}"})
        categories.append(category)
    tools = []
    for number, name in enumerate((
        "ChatGPT", "Claude", "Gemini", "Midjourney", "DeepL", "Perplexity", "Notion AI", "Canva", "Runway", "ElevenLabs",
    )):
        tool = Tool.objects.create(
            slug=name.lower().replace(" ", "-"), vendor=f"Anbieter {name}", website="https://example.com",
            language_support=["de", "en"], pricing_model="freemium", free_tier=True, rating="4.5",
        )
        tool.categories.add(categories[number % 3])
        _texts(tool, de={"name": name, "short_description": f"<p>{name} kurz erklärt.</p>",
                         "long_description": f"<p>{name} im Detail.</p>"},
               en={"name": name, "short_description": f"<p>{name} in short.</p>"})
        tier = PricingTier.objects.create(tool=tool)
        _texts(tier, de={"name": "Pro", "price_month": 20, "features": ["Schneller", "Mehr Kontingent"]})
        tools.append(tool)
    return categories, tools


def _glossary():
    group = uuid.uuid4()
    for language, definition, category in (
        ("de", "Eingabe an ein KI-Modell.", "Grundlagen"), ("en", "Input for an AI model.", "Basics"),
    ):
        GlossaryTerm.objects.create(term="Prompt", slug="prompt", language=language, translation_group=group,
                                    short_definition=definition, category=category)
    GlossaryTerm.objects.create(term="Halluzination", slug="halluzination", language="de",
                                short_definition="Erfundene Aussage eines Modells.")
