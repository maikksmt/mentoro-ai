"""Profiles of people and teams. Life dates only where the person has died."""

from dataclasses import dataclass

from .text import T


@dataclass(frozen=True)
class Profile:
    id: str
    name: str
    role: T
    text: T
    sources: tuple[str, ...]
    lived: str = ""
    #: id in images.py
    image: str = ""


PROFILES: tuple[Profile, ...] = (
    Profile(
        "church", "Alonzo Church", T("Logiker, Princeton", "Logician, Princeton"),
        T("Veröffentlichte 1936 als Erster eine Antwort auf das Entscheidungsproblem. Sein Lambda-Kalkül lebt in vielen Programmiersprachen fort, auch in Lisp.",
          "Was the first to publish an answer to the decision problem, in 1936. His lambda calculus lives on in many programming languages, including Lisp."),
        ("church1936", "mccarthy1960"), "1903–1995",
    ),
    Profile(
        "turing", "Alan Turing", T("Mathematiker, Cambridge und Manchester", "Mathematician, Cambridge and Manchester"),
        T("Beschrieb als junger Mathematiker die Maschine, die heute seinen Namen trägt, und 1950 das Nachahmungsspiel. Im selben Aufsatz beantwortete er neun Einwände gegen denkende Maschinen.",
          "As a young mathematician he described the machine that now bears his name, and in 1950 the imitation game. In the same paper he answered nine objections to thinking machines."),
        ("turing1936", "turing1950"), "1912–1954",
    ),
    Profile(
        "shannon", "Claude Shannon", T("Mathematiker, MIT und Bell Labs", "Mathematician, MIT and Bell Labs"),
        T("Übersetzte Logik in Schaltungen, begründete die Informationstheorie und gehörte 1955 zu den vier Antragstellern von Dartmouth.",
          "Translated logic into circuits, founded information theory and in 1955 was one of the four who signed the Dartmouth proposal."),
        ("shannon1938", "shannon1948", "dartmouth1955"), "1916–2001",
    ),
    Profile(
        "wiener", "Norbert Wiener", T("Mathematiker, MIT", "Mathematician, MIT"),
        T("Machte Rückkopplung zum gemeinsamen Thema von Technik und Biologie und gab der Kybernetik ihren Namen.",
          "Made feedback a common subject of engineering and biology, and gave cybernetics its name."),
        ("rosenblueth1943", "wiener1948"), "1894–1964", "wiener",
    ),
    Profile(
        "mccarthy", "John McCarthy", T("Informatiker, Dartmouth, MIT und Stanford", "Computer scientist, Dartmouth, MIT and Stanford"),
        T("Mitverfasser des Antrags, in dem „artificial intelligence“ als Name des Fachs auftaucht. Entwarf Lisp und setzte sein Leben lang auf Logik als Weg zur KI.",
          "Co-author of the proposal in which “artificial intelligence” appears as the name of the field. Designed Lisp and all his life relied on logic as the way to AI."),
        ("dartmouth1955", "mccarthy1960"), "1927–2011",
    ),
    Profile(
        "minsky", "Marvin Minsky", T("Mathematiker und KI-Forscher, MIT", "Mathematician and AI researcher, MIT"),
        T("Mitunterzeichner des Dartmouth-Antrags. Zusammen mit Seymour Papert zeigte er 1969, was ein einschichtiges Perzeptron grundsätzlich nicht kann.",
          "Co-signatory of the Dartmouth proposal. In 1969 he and Seymour Papert showed what a single-layer perceptron cannot do as a matter of principle."),
        ("dartmouth1955", "minsky1969"), "1927–2016",
    ),
    Profile(
        "newell-simon-shaw", "Allen Newell, Herbert Simon, Cliff Shaw",
        T("RAND Corporation und Carnegie-Institut in Pittsburgh", "RAND Corporation and Carnegie Institute in Pittsburgh"),
        T("Ein Team mit verteilten Rollen: Newell und Simon verstanden das Programm auch als Modell menschlichen Problemlösens, Shaw brachte es auf einem Rechner mit winzigem Speicher zum Laufen.",
          "A team with different roles: Newell and Simon also saw the program as a model of human problem solving, and Shaw got it running on a computer with a tiny memory."),
        ("newell1956", "simon1958"),
    ),
    Profile(
        "rosenblatt", "Frank Rosenblatt", T("Psychologe, Cornell", "Psychologist, Cornell"),
        T("Verstand das Perzeptron als Modell des Gehirns, nicht als Rechentrick. Er starb 1971 mit 43 Jahren und erlebte die Rückkehr seiner Idee nicht mehr.",
          "Saw the perceptron as a model of the brain, not as a trick of calculation. He died in 1971 at the age of 43 and did not live to see his idea return."),
        ("rosenblatt1958", "cornell-perceptron"), "1928–1971",
    ),
    Profile(
        "weizenbaum", "Joseph Weizenbaum", T("Informatiker, MIT", "Computer scientist, MIT"),
        T("Floh als jüdisches Kind mit seinen Eltern aus Nazideutschland in die USA. Schrieb ELIZA und wurde durch deren Wirkung selbst zum Skeptiker.",
          "As a Jewish child he fled from Nazi Germany to the United States with his parents. Wrote ELIZA and was turned into a sceptic by the effect it had."),
        ("weizenbaum1966", "mit2008"), "1923–2008", "weizenbaum",
    ),
    Profile(
        "spaerck-jones", "Karen Spärck Jones", T("Computerlinguistin, Cambridge", "Computational linguist, Cambridge"),
        T("Zeigte, dass die Seltenheit eines Wortes seinen Wert für die Suche bestimmt. Ihr Gewichtungsverfahren gehört bis heute zum Standard der Dokumentensuche.",
          "Showed that the rarity of a word determines its value for a search. Her weighting method is still part of the standard repertoire of document retrieval."),
        ("spaerckjones1972",), "1935–2007",
    ),
    Profile(
        "fukushima", "Kunihiko Fukushima", T("Ingenieur, NHK-Forschungslabor in Tokio", "Engineer, NHK research laboratories in Tokyo"),
        T("Übertrug den Aufbau der Sehrinde auf ein künstliches Netz. Sein Wechsel aus erkennenden und zusammenfassenden Schichten findet sich in den späteren faltenden Netzen wieder.",
          "Transferred the structure of the visual cortex to an artificial network. His alternation of detecting and pooling layers reappears in the later convolutional networks."),
        ("fukushima1980", "lecun2015"),
    ),
    Profile(
        "rumelhart-hinton-williams", "David Rumelhart, Geoffrey Hinton, Ronald Williams",
        T("San Diego und Pittsburgh", "San Diego and Pittsburgh"),
        T("Ihr Aufsatz erfand die Rückwärtsrechnung nicht, zeigte aber überzeugend, was sie in Netzen bewirkt: Innere Schichten bilden eigene Merkmale.",
          "Their paper did not invent the backward calculation, but it showed convincingly what it does in networks: inner layers form features of their own."),
        ("rumelhart1986", "linnainmaa1976"),
    ),
    Profile(
        "pearl", "Judea Pearl", T("Informatiker, UCLA in Los Angeles", "Computer scientist, UCLA in Los Angeles"),
        T("Gab Maschinen eine Sprache für Unsicherheit. Seine Netze aus Wahrscheinlichkeiten werden etwa in Diagnose und Fehlersuche eingesetzt.",
          "Gave machines a language for uncertainty. His networks of probabilities are used, for example, in diagnosis and troubleshooting."),
        ("pearl1988",),
    ),
    Profile(
        "cortes-vapnik", "Corinna Cortes, Vladimir Vapnik", T("AT&T Bell Labs, New Jersey", "AT&T Bell Labs, New Jersey"),
        T("Machten aus einer mathematischen Lerntheorie ein praktisches Verfahren, das auch mit widersprüchlichen Beispielen zurechtkommt.",
          "Turned a mathematical theory of learning into a practical method that also copes with contradictory examples."),
        ("cortes1995",),
    ),
    Profile(
        "hochreiter-schmidhuber", "Sepp Hochreiter, Jürgen Schmidhuber", T("München und Lugano", "Munich and Lugano"),
        T("Lösten das Problem, dass Fehlersignale über viele Zeitschritte verblassen. Ihre Speicherzelle hält den Fehler konstant.",
          "Solved the problem that error signals fade over many time steps. Their memory cell keeps the error constant."),
        ("hochreiter1997",),
    ),
    Profile(
        "li", "Fei-Fei Li", T("Informatikerin, Princeton und Stanford", "Computer scientist, Princeton and Stanford"),
        T("Leitete das Team hinter ImageNet, zu dem unter anderem Jia Deng und Olga Russakovsky gehörten. Setzte auf bessere Daten, als das Fach auf bessere Verfahren setzte.",
          "Led the team behind ImageNet, whose members included Jia Deng and Olga Russakovsky. Bet on better data when the field was betting on better methods."),
        ("deng2009", "russakovsky2015"), "", "li",
    ),
    Profile(
        "hinton", "Geoffrey Hinton", T("Informatiker und Psychologe, Toronto", "Computer scientist and psychologist, Toronto"),
        T("Hielt über Jahrzehnte an neuronalen Netzen fest. Turing-Preis für 2018 mit LeCun und Bengio, Nobelpreis für Physik 2024 mit John Hopfield.",
          "Held on to neural networks for decades. Turing Award for 2018 with LeCun and Bengio, Nobel Prize in Physics in 2024 with John Hopfield."),
        ("turingaward2018", "nobel2024physics"), "", "hinton",
    ),
    Profile(
        "lecun", "Yann LeCun", T("Informatiker, Bell Labs und New York University", "Computer scientist, Bell Labs and New York University"),
        T("Entwickelte mit seinem Team faltende Netze, die Handschrift lesen, Jahrzehnte bevor die Bauform berühmt wurde.",
          "With his team he developed convolutional networks that read handwriting, decades before the design became famous."),
        ("lecun1989", "turingaward2018"), "", "lecun",
    ),
    Profile(
        "bengio", "Yoshua Bengio", T("Informatiker, Université de Montréal", "Computer scientist, Université de Montréal"),
        T("Seine Gruppe brachte die Attention in die Übersetzung. Er leitet heute den Internationalen KI-Sicherheitsbericht.",
          "His group brought attention into translation. Today he chairs the International AI Safety Report."),
        ("bahdanau2014", "turingaward2018", "safety2026"), "", "bengio",
    ),
    Profile(
        "transformer-team", "Ashish Vaswani, Noam Shazeer, Niki Parmar, Jakob Uszkoreit, Llion Jones, Aidan Gomez, Łukasz Kaiser, Illia Polosukhin",
        T("Google und University of Toronto", "Google and University of Toronto"),
        T("Laut Aufsatz haben alle acht gleich viel beigetragen, die Reihenfolge der Namen ist zufällig.",
          "According to the paper all eight contributed equally, and the order of the names is random."),
        ("vaswani2017",),
    ),
    Profile(
        "alphafold-team", "John Jumper, Demis Hassabis", T("DeepMind, London", "DeepMind, London"),
        T("Stellvertretend für ein großes Team: Der AlphaFold-Aufsatz nennt mehr als 30 Beteiligte. Grundlage waren öffentlich gesammelte Proteinstrukturen aus Laboren in aller Welt.",
          "Representing a large team: the AlphaFold paper names more than 30 contributors. It was based on publicly collected protein structures from laboratories all over the world."),
        ("jumper2021", "nobel2024chemistry"),
    ),
    Profile(
        "buolamwini-gebru", "Joy Buolamwini, Timnit Gebru", T("MIT Media Lab und Microsoft Research", "MIT Media Lab and Microsoft Research"),
        T("Bauten für ihre Prüfung einen eigenen, ausgewogenen Satz Porträts auf, weil die üblichen Sammlungen überwiegend hellhäutige Menschen zeigten.",
          "For their test they built a balanced set of portraits of their own, because the usual collections mostly showed lighter-skinned people."),
        ("buolamwini2018",), "", "gebru",
    ),
    Profile(
        "rombach-team", "Robin Rombach, Andreas Blattmann, Dominik Lorenz, Patrick Esser, Björn Ommer",
        T("LMU München, Universität Heidelberg und Runway", "LMU Munich, Heidelberg University and Runway"),
        T("Ihre Arbeit machte aus einem Verfahren für Rechenzentren eines für den eigenen Rechner.",
          "Their work turned a method for data centres into one for your own computer."),
        ("rombach2022",),
    ),
)

PROFILES_BY_ID: dict[str, Profile] = {profile.id: profile for profile in PROFILES}
