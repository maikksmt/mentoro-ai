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
    #: What the picture shows and why it is here. Portraits have none.
    caption: T | None = None
    edits: T = _SCALED
    #: portrait: small, in a profile; margin: beside the text; text: in the
    #: text column; wide: across text and margin
    layout: str = "text"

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
        "differential-analyzer", 1440, 1080, (480, 960, 1440),
        T("Schwarz-Weiß-Foto: Ein Mann im hellen Anzug steckt ein Kabel in eine Schalttafel mit vielen Reihen runder Buchsen, zwischen denen schon Dutzende Kabel hängen.",
          "Black-and-white photo: a man in a light suit plugs a cable into a panel with many rows of round sockets, with dozens of cables already hanging between them."),
        "NASA Glenn Research Center (NACA)", PUBLIC_DOMAIN,
        "https://images.nasa.gov/details/GRC-1951-C-27875",
        T("Rechnen vor dem Digitalcomputer: Harry Mergler an einem Differentialanalysator der NACA, 1951. Die Bauart stammt von Vannevar Bush am MIT. Für jede neue Rechnung mussten Kabel umgesteckt werden.",
          "Calculating before the digital computer: Harry Mergler at a differential analyzer of the NACA, 1951. The type goes back to Vannevar Bush at MIT. Cables had to be moved for every new calculation."),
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
    Image("wiener", 192, 192, (96, 192), T("Norbert Wiener", "Norbert Wiener"),
          "Konrad Jacobs, Mathematisches Forschungsinstitut Oberwolfach", "CC BY-SA 2.0 DE",
          _commons("Norbert wiener.jpg"), edits=_CROPPED, layout="portrait"),
    Image("weizenbaum", 192, 192, (96, 192), T("Joseph Weizenbaum, 2005", "Joseph Weizenbaum, 2005"),
          "Ulrich Hansen", "CC BY-SA 3.0", _commons("Joseph Weizenbaum.jpg"),
          edits=_CROPPED, layout="portrait"),
    Image("li", 192, 192, (96, 192), T("Fei-Fei Li, 2017", "Fei-Fei Li, 2017"),
          "ITU Pictures", "CC BY 2.0", _commons("Fei-Fei Li at AI for Good 2017.jpg"),
          edits=_CROPPED, layout="portrait"),
)

IMAGES_BY_ID: dict[str, Image] = {image.id: image for image in IMAGES}
