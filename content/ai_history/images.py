"""Pictures of the page. Rights and edits in full: docs/AI_HISTORY_ASSETS.md.

The files are made by scripts/build_ai_history_images.py, which also reads
``widths`` from here.
"""

import re
from dataclasses import dataclass

from .text import T

DIRECTORY = "img/ai-history"

_LICENCES = {
    "CC BY 2.0": "https://creativecommons.org/licenses/by/2.0/",
    "CC BY 4.0": "https://creativecommons.org/licenses/by/4.0/",
    "CC BY-SA 2.0": "https://creativecommons.org/licenses/by-sa/2.0/",
    "CC BY-SA 2.0 DE": "https://creativecommons.org/licenses/by-sa/2.0/de/",
    "CC BY-SA 3.0": "https://creativecommons.org/licenses/by-sa/3.0/",
    "CC BY-SA 4.0": "https://creativecommons.org/licenses/by-sa/4.0/",
}
PUBLIC_DOMAIN = "Public domain"


def _commons(name: str) -> str:
    return "https://commons.wikimedia.org/wiki/File:" + name.replace(" ", "_")


_SCALED = T("verkleinert, Dateiformat geändert", "scaled down, file format changed")
_CROPPED = T("Ausschnitt, verkleinert, Dateiformat geändert", "cropped, scaled down, file format changed")


@dataclass(frozen=True)
class Image:
    id: str
    width: int
    height: int
    #: Widths of the files, the largest last
    widths: tuple[int, ...]
    alt: T
    creator: str
    licence: str
    source_url: str
    #: What the picture shows and why it is here. A portrait has one
    #: only when the profile names several people.
    caption: T | None = None
    edits: T = _SCALED
    #: portrait: small, in a profile; margin: beside the text; text: in the
    #: text column; wide: across text and margin
    layout: str = "text"
    #: Day on which the original was retrieved
    retrieved: str = "2026-12-28"

    @property
    def licence_url(self) -> str:
        return _LICENCES.get(self.licence, "")

    @property
    def is_public_domain(self) -> bool:
        return self.licence == PUBLIC_DOMAIN

    @property
    def title(self) -> str:
        """What it shows, in a few words: the beginning of the caption."""
        return re.split(r"[.:](?: |$)", str(self.caption or self.alt))[0]

    def path(self, width: int, extension: str) -> str:
        return f"{DIRECTORY}/{self.id}-{width}.{extension}"


IMAGES: tuple[Image, ...] = (
    Image(
        "computer-room", 1920, 1080, (640, 1280, 1920),
        T("Schwarz-Weiß-Foto eines großen Computerraums: Frauen und Männer arbeiten an Schreibtischen, Lochkartengeräten und Bandlaufwerken, in der Mitte steht das Bedienpult eines IBM 704.",
          "Black-and-white photo of a large computer room: women and men work at desks, punched-card machines and tape drives, with the console of an IBM 704 in the middle."),
        "NASA Langley Research Center (NACA)", PUBLIC_DOMAIN,
        "https://images.nasa.gov/details/LRC-1957-B701_P-05391",
        T("Rechenzentrum der US-Luftfahrtbehörde NACA in Langley, Dezember 1957. Auf einem Rechner desselben Typs, dem IBM 704, lernte 1958 das Perzeptron.",
          "Computing centre of the US aeronautics agency NACA in Langley, December 1957. In 1958 the perceptron learned on a computer of the same type, the IBM 704."),
        _CROPPED, "hero",
    ),
    Image(
        "lovelace-table", 1920, 1303, (640, 1280, 1920),
        T("Vergilbte gedruckte Falttafel: 25 nummerierte Rechenschritte stehen untereinander, daneben in vielen Spalten die Werte der einzelnen Speicherplätze.",
          "Yellowed printed fold-out table: 25 numbered steps of a calculation one below the other, beside them many columns with the values of the individual storage places."),
        "Ada Lovelace, Scientific Memoirs 3; Scan: Natural History Museum Library, London", PUBLIC_DOMAIN,
        "https://archive.org/details/scientificmemoir03memo",
        T("Ada Lovelaces Tabelle von 1843. In 25 Schritten legt sie fest, wie die Analytical Engine Bernoulli-Zahlen berechnen sollte. Oft wird sie das erste Computerprogramm genannt. Ob zu Recht, ist umstritten.",
          "Ada Lovelace's table of 1843. In 25 steps it sets out how the Analytical Engine was to calculate Bernoulli numbers. It is often called the first computer program. Whether rightly so is disputed."),
        _CROPPED, retrieved="2026-12-29",
    ),
    Image(
        "differential-analyzer", 720, 540, (360, 720),
        T("Schwarz-Weiß-Foto: Ein Mann im hellen Anzug steckt ein Kabel in eine Schalttafel mit vielen Reihen runder Buchsen, zwischen denen schon Dutzende Kabel hängen.",
          "Black-and-white photo: a man in a light suit plugs a cable into a panel with many rows of round sockets, with dozens of cables already hanging between them."),
        "NASA Glenn Research Center (NACA)", PUBLIC_DOMAIN,
        "https://images.nasa.gov/details/GRC-1951-C-27875",
        T("Rechnen vor dem Digitalcomputer: Harry Mergler an einem Differentialanalysator der NACA, 1951. Die Bauart stammt von Vannevar Bush am MIT. Für jede neue Rechnung mussten Kabel umgesteckt werden.",
          "Calculating before the digital computer: Harry Mergler at a differential analyzer of the NACA, 1951. The type goes back to Vannevar Bush at MIT. Cables had to be moved for every new calculation."),
        layout="margin",
    ),
    Image(
        "eniac", 1440, 988, (480, 960, 1440),
        T("Schwarz-Weiß-Foto: Zwei Frauen stehen vor einer raumhohen Wand aus Schaltschränken mit Drehknöpfen, Buchsen und vielen Kabeln. Eine von ihnen greift an die Schalter.",
          "Black-and-white photo: two women stand in front of a wall of cabinets as high as the room, with dials, sockets and many cables. One of them reaches for the switches."),
        "U.S. Army", PUBLIC_DOMAIN,
        _commons("Two women operating ENIAC (full resolution).jpg"),
        T("Jean Jennings (links) und Frances Bilas am ENIAC, 1946. Sie bereiten den Rechner auf seine öffentliche Vorführung im Februar vor.",
          "Jean Jennings (left) and Frances Bilas at the ENIAC, 1946. They are preparing the computer for its public demonstration in February."),
        retrieved="2026-12-29",
    ),
    Image(
        "dartmouth-hall", 720, 516, (360, 720),
        T("Schwarz-Weiß-Foto eines langen weißen Holzgebäudes mit Uhr und Glockenturm, davor kahle Bäume und Herbstlaub.",
          "Black-and-white photo of a long white wooden building with a clock and a bell tower, bare trees and autumn leaves in front."),
        "Detroit Publishing Co., Library of Congress", PUBLIC_DOMAIN,
        "https://www.loc.gov/item/2016808240/",
        T("Dartmouth Hall um 1900. Am selben College in Hanover, New Hampshire, fand 1956 der Workshop statt.",
          "Dartmouth Hall around 1900. The workshop of 1956 took place at the same college in Hanover, New Hampshire."),
        _CROPPED,
        layout="margin",
    ),
    Image(
        "perceptron", 1280, 1002, (480, 960, 1280),
        T("Foto: Ein Mann im weißen Hemd stellt die von zwei Lampen beleuchtete Kamera des Mark I Perceptron ein. Links hängt ein großer weißer Buchstabe C, rechts stehen Schränke voller Technik.",
          "Photo: a man in a white shirt adjusts the camera of the Mark I Perceptron, lit by two lamps. A large white letter C hangs on the left, cabinets full of equipment stand on the right."),
        "National Museum of the U.S. Navy", PUBLIC_DOMAIN,
        _commons("330-PSA-80-60 (USN 710739) (20897323365).jpg"),
        T("Das Mark I Perceptron, 1960: Aus dem Programm war eine eigene Maschine geworden, die Buchstaben erkennen lernte.",
          "The Mark I Perceptron, 1960: the program had become a machine of its own that learned to recognise letters."),
    ),
    Image(
        "shakey", 600, 954, (300, 600),
        T("Schwarz-Weiß-Foto eines Roboters auf Rädern: unten ein Kasten mit Elektronik, darüber ein Aufbau mit Kamera und Antenne. Englische Schilder benennen die Teile, etwa Entfernungsmesser, Stoßfühler und Antriebsrad.",
          "Black-and-white photo of a robot on wheels: a box of electronics below, a mount with camera and antenna above it. Labels name the parts, such as range finder, bump detector and drive wheel."),
        "SRI International", "CC BY-SA 3.0", _commons("SRI Shakey with callouts.jpg"),
        T("Shakey, 1972. Kamera, Entfernungsmesser und Stoßfühler lieferten die Daten, mit denen er seine Wege plante.",
          "Shakey, 1972. Camera, range finder and bump detectors supplied the data from which it planned its paths."),
        layout="margin", retrieved="2026-12-29",
    ),
    Image(
        "vax", 560, 688, (280, 560),
        T("Farbfoto: Zwei Männer lesen einen Ausdruck, vor ihnen stehen zwei Rechnerschränke mit der Aufschrift VAX 11/780.",
          "Colour photo: two men read a printout, in front of them stand two computer cabinets labelled VAX 11/780."),
        "Tom Trower, NASA Ames Research Center", PUBLIC_DOMAIN,
        "https://images.nasa.gov/details/ARC-1980-AC80-0531-8",
        T("Eine VAX-11/780 bei der NASA, 1980. Welche Teile zu einer Bestellung gehörten, prüfte bei DEC das Expertensystem XCON.",
          "A VAX-11/780 at NASA, 1980. At DEC the expert system XCON checked which parts belonged to an order."),
        _CROPPED,
        layout="margin",
    ),
    Image(
        "mission-control", 1440, 960, (480, 960, 1440),
        T("Farbfoto aus dem Kontrollzentrum der NASA: Vorn arbeitet ein Mann an einem Pult mit vielen Tasten und kleinem Textbildschirm, daneben sitzt ein zweiter vor einem Computer mit farbiger Grafik.",
          "Colour photo from NASA's Mission Control: in front a man works at a console with many keys and a small text screen, beside him a second man sits at a computer with colour graphics."),
        "NASA Johnson Space Center", PUBLIC_DOMAIN,
        "https://images.nasa.gov/details/S88-38979",
        T("Alt und neu im Kontrollzentrum der NASA in Houston, Juni 1988: vorn die üblichen Anzeigen, dahinter ein Expertensystem, das die Daten des Space Shuttle in Echtzeit überwachen half.",
          "Old and new in NASA's Mission Control in Houston, June 1988: the usual displays in front, behind them an expert system that helped to monitor the data of the Space Shuttle in real time."),
        _CROPPED,
    ),
    Image(
        "deep-blue", 400, 601, (400,),
        T("Zwei schwarze, fensterlose Computerschränke nebeneinander auf einem Podest in einem Museum.",
          "Two black, windowless computer cabinets side by side on a plinth in a museum."),
        "James the photographer", "CC BY 2.0", _commons("Deep Blue.jpg"),
        T("Zwei Schränke eines Rechners der Bauart von Deep Blue, ausgestellt im Computer History Museum.",
          "Two cabinets of a computer of the Deep Blue type, on display at the Computer History Museum."),
        layout="margin",
    ),
    Image(
        "mnist", 594, 361, (594,),
        T("Zehn Reihen handgeschriebener Ziffern von 0 bis 9, jede in vielen verschiedenen Handschriften.",
          "Ten rows of handwritten digits from 0 to 9, each in many different hands."),
        "Josef Steppan", "CC BY-SA 4.0", _commons("MnistExamples.png"),
        T("Beispiele aus MNIST. Für dich ist jede Ziffer sofort klar. Eine Regel, die alle Varianten abdeckt, ist kaum zu formulieren.",
          "Examples from MNIST. Each digit is obvious to you at once. A rule that covers every variant is hard to put into words."),
        T("Dateiformat geändert", "file format changed"),
    ),
    Image(
        "data-center", 1200, 750, (480, 960, 1200),
        T("Farbfoto einer dunklen Halle: Eine lange Reihe schwarzer Rechnerschränke mit Gittertüren zieht sich nach hinten, dahinter schimmert blaues Licht.",
          "Colour photo of a dark hall: a long row of black computer cabinets with mesh doors stretches into the distance, with blue light glowing behind it."),
        "NASA Ames Research Center", PUBLIC_DOMAIN,
        "https://images.nasa.gov/details/ACD15-0062-004",
        T("Der Supercomputer Pleiades der NASA, 2015. Er rechnete für Forschung und Raumfahrt, nicht für Chatbots. Auch KI-Modelle entstehen aber in Hallen voller Rechnerschränke, die Strom zum Rechnen und zum Kühlen brauchen.",
          "NASA's supercomputer Pleiades, 2015. It calculated for research and space flight, not for chatbots. But AI models, too, are made in halls full of computer cabinets that need electricity for computing and for cooling."),
        _CROPPED, retrieved="2026-12-29",
    ),
    Image("wiener", 192, 192, (96, 192), T("Norbert Wiener", "Norbert Wiener"),
          "Konrad Jacobs, Mathematisches Forschungsinstitut Oberwolfach", "CC BY-SA 2.0 DE",
          _commons("Norbert wiener.jpg"), edits=_CROPPED, layout="portrait"),
    Image("weizenbaum", 192, 192, (96, 192), T("Joseph Weizenbaum, 2005", "Joseph Weizenbaum, 2005"),
          "Ulrich Hansen", "CC BY-SA 3.0", _commons("Joseph Weizenbaum.jpg"),
          edits=_CROPPED, layout="portrait"),
    Image("li", 192, 192, (96, 192), T("Fei-Fei Li, 2017", "Fei-Fei Li, 2017"),
          "ITU Pictures", "CC BY 2.0", _commons("Fei-Fei Li at AI for Good 2017.jpg"),
          edits=_CROPPED, layout="portrait"),
    Image("hinton", 192, 192, (96, 192), T("Geoffrey Hinton, 2013", "Geoffrey Hinton, 2013"),
          "Eviatar Bach; WikiPedant", "CC BY-SA 3.0", _commons("Geoffrey Hinton at UBC.jpg"),
          edits=_CROPPED, layout="portrait", retrieved="2026-12-29"),
    Image("lecun", 192, 192, (96, 192), T("Yann LeCun, 2018", "Yann LeCun, 2018"),
          "École polytechnique, J. Barande", "CC BY-SA 2.0", "https://www.flickr.com/photos/117994717@N06/29146901108/",
          edits=_CROPPED, layout="portrait", retrieved="2026-12-29"),
    Image("bengio", 192, 192, (96, 192), T("Yoshua Bengio, 2019", "Yoshua Bengio, 2019"),
          "Maryse Boyce", "CC BY 4.0", _commons("Yoshua Bengio 2019 cropped.jpg"),
          edits=_CROPPED, layout="portrait", retrieved="2026-12-29"),
    Image("gebru", 192, 192, (96, 192), T("Timnit Gebru, 2018", "Timnit Gebru, 2018"),
          "Kimberly White, Getty Images for TechCrunch", "CC BY 2.0", _commons("Timnit Gebru crop.jpg"),
          T("Im Bild Timnit Gebru, 2018", "In the picture Timnit Gebru, 2018"),
          edits=_CROPPED, layout="portrait", retrieved="2026-12-29"),
)

IMAGES_BY_ID: dict[str, Image] = {image.id: image for image in IMAGES}
