"""
Writes the source matrix and the list of pictures of the page "History of AI".

    python scripts/document_ai_history.py

Both documents come from content/ai_history/ and the English chapter texts, so
they cannot drift apart from the page; content/tests/test_ai_history.py fails
when they are out of date.
"""

import re
import sys
from collections import defaultdict
from html import unescape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from content.ai_history.chapters import CHAPTERS, RESEARCH_DATE
from content.ai_history.images import IMAGES
from content.ai_history.people import PROFILES
from content.ai_history.sources import SOURCES
from content.ai_history.timeline import MILESTONES

TEMPLATES = ROOT / "templates" / "content" / "ai_history"
NOTICE = "<!-- Written by scripts/document_ai_history.py. Do not edit by hand. -->\n"

KINDS = {
    "original": "original", "institution": "institution",
    "provider": "provider about itself", "secondary": "secondary",
}

SOURCES_HEAD = f"""{NOTICE}
# History of AI: source matrix

Research completed on **{RESEARCH_DATE}**. Page: `/de/ai-history/`,
`/en/ai-history/`; see [AI_HISTORY.md](AI_HISTORY.md).

Every number on the page leads to one of these sources. The column "Carries"
quotes the statement of the English text in front of the number (the German
text says the same at the same place) and names the milestones, profiles and
diagrams that rest on the source.

## How the sources were checked

- Bibliographic data of papers and books (authors, title, journal, year, DOI)
  were compared with Crossref or arXiv, web pages were opened.
- For 2025 and 2026 the page or document itself was read, because nothing can
  be taken from memory there. Figures come from that reading.
- For classical papers behind a paywall, the statements stay within what the
  abstract and the historical literature in this list support. They were not
  all read in full.
- The Lighthill report is only available as a scan. It is paraphrased, not quoted.
- The page of the ACM on the Turing Award refuses automated access; its content
  was confirmed through search results.
- What a company says about itself is marked "provider about itself" on the
  page, too. It is presented as that company's account.

## Dates

An event, its publication and its availability can lie apart. The page names
the year of the event and mentions the other where it matters: Turing's paper
was presented in 1936 and its volume is dated 1937, the name "artificial
intelligence" is in the proposal of 1955 and the workshop took place in 1956,
AlphaFold 2 was shown in late 2020 and published in 2021, DeepSeek-R1 appeared
in January 2025 and was published in Nature in September 2025, the AI Act was
adopted in 2024 and applies in stages.
"""

ASSETS_HEAD = f"""{NOTICE}
# History of AI: pictures and their rights

The table names the day on which each original was retrieved. The files in
`static/img/ai-history/` are scaled copies, delivered by MentoroAI itself; the
page loads nothing from other servers. `scripts/build_ai_history_images.py`
makes them from the originals.

Creator, licence and source stand on the page itself: below each picture, in
the profile, and once more in the list "Image credits".

## Rules for new pictures

- Only with a known creator, a clear licence and a page that proves both.
- Works under CC BY-SA stay under their licence after editing. The edits are
  named, as the licence asks.
- No pictures made by AI that could pass for historical ones, and no invented
  portraits.
- Not used because of unclear rights: the portrait of Alan Turing from 1951
  (Elliott & Fry), a screenshot of ELIZA, a photo of the car Stanley without a
  named creator.
- Wikimedia Commons and Flickr refuse downloads by scripts: fetch originals from
  there in a browser.

## Historical pictures and portraits
"""

ASSETS_FOOT = """
## Own work

Made for this page. The diagrams and the noise pictures are available under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), credit "MentoroAI", as far as there are rights
that can be given. The files of the diagrams are also under the GPL like all templates. The preview
pictures carry the logo and are brand assets. Details: [BRAND_ASSETS_LICENSE.md](BRAND_ASSETS_LICENSE.md).

| Asset | Content |
|---|---|
| `graphics/neuron.html` | how an artificial neuron decides |
| `graphics/rules-vs-learning.html` | rules and learning compared by means of a spam filter |
| `graphics/eliza.html` | the principle of ELIZA with an own example |
| `graphics/network.html` | how a network learns from an error |
| `graphics/data-hardware-training.html` | data, hardware and training; growth of the weights |
| `graphics/two-lines.html` | lines of symbolic and neural AI |
| `graphics/transformer.html` | how a transformer works |
| `graphics/protein.html` | chain and folded shape of a protein, own drawing from the measured coordinates of PDB entry [6Y4F](https://www.rcsb.org/structure/6Y4F) (data under CC0), retrieved 2026-12-29 |
| `graphics/multimodal.html` | media in a shared space, image from noise |
| `graphics/jagged.html` | success rates reported by the AI Index 2026 of Stanford University, own drawing; the report has a licence of its own |
| `noise-1.webp` to `noise-4.webp` | own drawing of a lighthouse with noise added by calculation, not the output of an AI model |
| `og-de.jpg`, `og-en.jpg` | preview for shared links: `computer-room` with logo and title of the page, built in the design lab |

The diagrams are HTML, CSS and SVG in `templates/content/ai_history/`, with
the same texts in both languages and a version in words below each.

NASA material is generally free of copyright in the United States. NASA must
not appear to endorse anything. The page uses the pictures only as historical
documents and names the source; people who can be recognised in them must not be
used for advertising.
"""


def cell(text) -> str:
    return " ".join(str(text).split()).replace("|", "\\|")


def statements(html: str):
    """Every citation with the sentence in front of it."""
    parts = re.split(r"\{% cite (.*?) %\}", html)
    for before, ids in zip(parts[::2], parts[1::2], strict=False):
        paragraph = re.split(r"</p>|</h3>|</li>|</h4>", before)[-1]
        text = unescape(re.sub(r"<[^>]+>|\{%.*?%\}", "", paragraph)).strip(" ,\n")
        sentence = re.split(r"(?<=[.?!”])\s+(?=[A-Z“])", text)[-1]
        yield re.findall(r'"([^"]+)"', ids), sentence


def sources_document() -> str:
    uses = defaultdict(list)
    for name in ("intro", *(chapter.id for chapter in CHAPTERS), "conclusion"):
        text = (TEMPLATES / "text" / "en" / f"{name}.html").read_text(encoding="utf-8")
        for ids, sentence in statements(text):
            for source in ids:
                uses[source].append(f"{name}: {sentence}")
    for path in sorted((TEMPLATES / "graphics").glob("*.html")):
        for source in dict.fromkeys(re.findall(r'\{% cite "([^"]+)" %\}', path.read_text(encoding="utf-8"))):
            uses[source].append(f"*diagram* {path.stem}")
    for milestone in MILESTONES:
        for source in milestone.sources:
            uses[source].append(f"*milestone* {milestone.year} {milestone.title.en}")
    for profile in PROFILES:
        for source in profile.sources:
            uses[source].append(f"*profile* {profile.name.split(',')[0]}")

    numbers = {source.id: number for number, source in enumerate(SOURCES, start=1)}
    lines = [SOURCES_HEAD]
    for chapter in CHAPTERS:
        lines += [f"\n## {chapter.number}. {chapter.title.en}\n", "| No. | Source | Kind | Carries |", "|---|---|---|---|"]
        for source in SOURCES:
            if source.chapter == chapter.id:
                date = f", {source.date}" if source.date else ""
                lines.append(
                    f"| {numbers[source.id]} | {cell(source.authors)}: [{cell(source.title)}]({source.url}). "
                    f"{cell(source.published)}{date} (`{source.id}`) | {KINDS[source.kind]} | "
                    f"{'<br>'.join(cell(use) for use in uses[source.id])} |"
                )
    return "\n".join(lines) + "\n"


def assets_document() -> str:
    lines = [ASSETS_HEAD, "| Picture | Shows | Creator | Licence | Source | Retrieved | Edits |", "|---|---|---|---|---|---|---|"]
    for image in IMAGES:
        licence = f"[{image.licence}]({image.licence_url})" if image.licence_url else image.licence
        lines.append(
            f"| `{image.id}` | {cell(image.caption.en if image.caption else image.alt.en)} | {cell(image.creator)} | "
            f"{licence} | [original]({image.source_url}) | {image.retrieved} | {cell(image.edits.en)} |"
        )
    return "\n".join(lines) + "\n" + ASSETS_FOOT


DOCUMENTS = {
    ROOT / "docs" / "AI_HISTORY_SOURCES.md": sources_document,
    ROOT / "docs" / "AI_HISTORY_ASSETS.md": assets_document,
}

if __name__ == "__main__":
    for target, document in DOCUMENTS.items():
        target.write_text(document(), encoding="utf-8")
        print(target.relative_to(ROOT))
