"""The eight chapters. Their ids are anchors in public links: never change them."""

from dataclasses import dataclass

from .text import T, current_language

#: Day on which the research was completed. Change it only after an actual
#: review of the content (docs/AI_HISTORY.md).
RESEARCH_DATE = "2026-12-28"


@dataclass(frozen=True)
class Chapter:
    id: str
    number: int
    period: T
    title: T
    #: One sentence for the head of the chapter
    lead: T
    #: Slugs (German, English) of glossary terms and guides. Links appear only
    #: for entries that exist in the database.
    glossary: tuple[tuple[str, str], ...] = ()
    guides: tuple[tuple[str, str], ...] = ()

    @property
    def text_template(self) -> str:
        return f"content/ai_history/text/{current_language()}/{self.id}.html"


CHAPTERS: tuple[Chapter, ...] = (
    Chapter(
        "foundations", 1, T("1930er bis 1950", "1930s to 1950"),
        T("Die wissenschaftlichen Fundamente", "The scientific foundations"),
        T("Bevor es Computer gibt, klärt die Mathematik, was sich überhaupt berechnen lässt.",
          "Before there are computers, mathematics settles what can be computed at all."),
        glossary=(("kunstliche-intelligenz-ai", "artificial-intelligence-ai"),
                  ("algorithmus", "algorithm")),
    ),
    Chapter(
        "new-field", 2, T("1950er bis 1960er", "1950s to 1960s"),
        T("KI wird zum Forschungsgebiet", "AI becomes a field of research"),
        T("Ein Förderantrag gibt dem Fach seinen Namen, und zwei Wege trennen sich: Regeln und Lernen.",
          "A funding proposal gives the field its name, and two paths part: rules and learning."),
        glossary=(("perzeptron", "perceptron"),
                  ("maschinelles-lernen-ml", "machine-learning-ml")),
        guides=(("ki-machine-learning-deep-learning", "ai-machine-learning-deep-learning"),),
    ),
    Chapter(
        "hopes-and-limits", 3, T("1960er bis 1970er", "1960s to 1970s"),
        T("Aufbruch und Ernüchterung", "Great hopes and hard limits"),
        T("Programme plaudern, planen und fahren durch Räume. Dann holt die wirkliche Welt sie ein.",
          "Programs chat, plan and drive through rooms. Then the real world catches up with them."),
        glossary=(("chatbot", "chatbot"), ("robotik", "robotics"),
                  ("natural-language-processing-nlp", "natural-language-processing-nlp")),
    ),
    Chapter(
        "expert-systems", 4, T("1980er bis frühe 1990er", "1980s to early 1990s"),
        T("Expertensysteme und Rückschläge", "Expert systems and setbacks"),
        T("Regeln werden zum Geschäft und scheitern an ihrer Pflege. Im Stillen lernen Netze, aus Fehlern zu lernen.",
          "Rules become a business and fail on their upkeep. Quietly, networks learn to learn from errors."),
        glossary=(("neuronales-netz", "neural-network"),
                  ("convolutional-neural-network-cnn", "convolutional-neural-network-cnn")),
        guides=(("was-ist-ein-neuronales-netz", "what-is-a-neural-network"),),
    ),
    Chapter(
        "learning-from-data", 5, T("1990er bis 2009", "1990s to 2009"),
        T("Lernen aus Daten", "Learning from data"),
        T("Statistik ersetzt Regeln, und KI zieht unbemerkt in den Alltag ein.",
          "Statistics replace rules, and AI moves into everyday life unnoticed."),
        glossary=(("uberwachtes-lernen", "supervised-learning"),
                  ("bestarkendes-lernen-rl", "reinforcement-learning-rl"),
                  ("long-short-term-memory-lstm", "long-short-term-memory-lstm"),
                  ("trainingsdaten", "training-data")),
    ),
    Chapter(
        "deep-learning", 6, T("2010 bis 2016", "2010 to 2016"),
        T("Der Durchbruch des Deep Learning", "The breakthrough of deep learning"),
        T("Eine alte Idee trifft auf Millionen Bilder und Grafikkarten aus Spielecomputern.",
          "An old idea meets millions of images and graphics cards from gaming computers."),
        glossary=(("deep-learning", "deep-learning"), ("gpu-tpu", "gpu-tpu"),
                  ("computer-vision", "computer-vision"),
                  ("generative-adversarial-network-gan", "generative-adversarial-network-gan")),
    ),
    Chapter(
        "transformers", 7, T("2017 bis 2021", "2017 to 2021"),
        T("Transformer und Basismodelle", "Transformers and foundation models"),
        T("Eine Bauform für Übersetzungen wird zur Grundlage fast aller großen Modelle.",
          "A design for translation becomes the basis of almost all large models."),
        glossary=(("transformer", "transformer"),
                  ("attention-mechanismus", "attention-mechanism"),
                  ("token-nlp", "token-nlp"), ("transfer-learning", "transfer-learning"),
                  ("bias-verzerrung", "bias")),
        guides=(("bessere-prompts-schreiben", "how-to-improve-your-prompts"),),
    ),
    Chapter(
        "generative-ai", 8, T("2022 bis Ende 2026", "2022 to the end of 2026"),
        T("Generative KI im Alltag", "Generative AI in everyday life"),
        T("Hunderte Millionen Menschen sprechen mit Modellen. Was daraus wird, ist offen.",
          "Hundreds of millions of people talk to models. What will come of it is open."),
        glossary=(("large-language-model-llm", "large-language-model-llm"),
                  ("multimodales-modell", "multimodal-model"), ("ki-agent", "ai-agent"),
                  ("open-source-ki", "open-source-ai"), ("halluzination", "hallucination"),
                  ("eu-ai-act-ki-verordnung", "eu-ai-act"),
                  ("urheberrecht-und-ki", "copyright-and-ai"), ("green-ai", "green-ai")),
        guides=(("sicher-mit-lokalen-ki-modellen-arbeiten-ollama-fur-einsteiger",
                 "working-safely-with-local-ai-models-ollama-for-beginners"),
                ("ki-datenschutz-worauf-achten", "ai-data-privacy-what-to-watch-out-for")),
    ),
)

CHAPTERS_BY_ID: dict[str, Chapter] = {chapter.id: chapter for chapter in CHAPTERS}
