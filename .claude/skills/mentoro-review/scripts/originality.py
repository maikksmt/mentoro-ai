#!/usr/bin/env python3
"""
Looks for wording a draft shares with its sources. Standard library only.

    originality.py draft.md [address or file ...]

Compares both languages with every outside address in draft.md, in the research.md beside
it and in the arguments. It reports runs of equal words and sentences that are alike.
It finds candidates and judges nothing: names, titles, commands and marked quotes are fine.
It cannot see a close translation, and it does not know pages nobody gave it.
"""
from __future__ import annotations

import html.parser
import ipaddress
import math
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

#: Equal words in a row: worth a look, and most likely too close. Settings of this
#: project, no recognised standard.
RUN, LONG_RUN = 6, 8
#: Weighted likeness of two sentences (0 to 1) that is worth a look.
ALIKE = 0.42
SHORTEST_SENTENCE = 7
LARGEST_PAGE = 3_000_000
OWN_SITE = "mentoro-ai.com"

WORD = re.compile(r"[^\W_]+(?:['’-][^\W_]+)*")
ADDRESS = re.compile(r"https?://[^\s)<>\"'\]|]+")
QUOTES = re.compile(r"„[^“”\"]+[“”\"]|“[^”]+”|\"[^\"\n]+\"|«[^»]+»")


class _Text(html.parser.HTMLParser):
    SKIPPED = frozenset({"script", "style", "noscript", "template", "svg"})
    BLOCKS = frozenset({"p", "li", "h1", "h2", "h3", "h4", "h5", "h6", "td", "th", "div", "br", "tr", "section", "blockquote", "pre"})

    def __init__(self):
        super().__init__()
        self.parts, self.skipping = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIPPED:
            self.skipping += 1
        elif tag in self.BLOCKS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIPPED:
            self.skipping = max(0, self.skipping - 1)
        elif tag in self.BLOCKS:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skipping:
            self.parts.append(data)


def page_text(source: str) -> str:
    reader = _Text()
    reader.feed(source)
    return "".join(reader.parts)


def _public(address: str) -> bool:
    if not address.startswith(("http://", "https://")):
        return False
    host = urllib.parse.urlsplit(address).hostname or ""
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        return False
    try:
        return ipaddress.ip_address(host).is_global
    except ValueError:
        return "." in host


class _PublicOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _public(newurl):
            raise urllib.error.URLError("leads to an address that is not public")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(address: str) -> str:
    if not _public(address):
        raise ValueError("not a public web address")
    request = urllib.request.Request(address, headers={"User-Agent": "Mozilla/5.0 (compatible; originality-check)"})
    with urllib.request.build_opener(_PublicOnly).open(request, timeout=20) as answer:
        kind = answer.headers.get_content_type()
        if kind not in ("text/html", "application/xhtml+xml", "text/plain", "text/markdown"):
            raise ValueError(f"cannot be read here: {kind}")
        text = answer.read(LARGEST_PAGE).decode(answer.headers.get_content_charset() or "utf-8", "replace")
    return page_text(text) if "html" in kind else text


def words(text: str) -> list[str]:
    return [word.replace("’", "'").lower() for word in WORD.findall(text)]


def sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?:])\s+|\n+", text)
    return [part.strip() for part in parts if len(words(part)) >= SHORTEST_SENTENCE]


def plain(markdown: str) -> str:
    """The words a reader sees. Headings, list marks and the targets of links go."""
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", markdown)
    text = re.sub(r"^(@@ (?:de|en) section:|:::\w*|```\w*|#+|[-*]|\d+\.)[ \t]*", "", text, flags=re.MULTILINE)
    text = re.sub(r"^[ \t]*\|?[ \t:|-]+\|?[ \t]*$", "", text, flags=re.MULTILINE)
    return text.replace("|", "\n").replace("**", "").replace("`", "")


def languages(draft: str) -> dict[str, str]:
    """Text of each language without the settings; a file without them is one text."""
    found: dict[str, list[str]] = {}
    current = None
    for line in draft.replace("\r\n", "\n").split("\n"):
        start = re.match(r"@@ (de|en)\b", line)
        if start:
            current = start[1]
            line = line if "section:" in line else ""
        if current and not re.match(r"(slug|topic): ", line):
            found.setdefault(current, []).append(re.sub(r"^(title|short|persona): ", "", line))
    return {code: plain("\n".join(lines)) for code, lines in found.items()} or {"text": plain(draft)}


def runs(mine: list[str], theirs: list[str]) -> list[tuple[int, int]]:
    """Longest runs of equal words as (start in mine, length), without overlaps."""
    places: dict[tuple[str, ...], list[int]] = {}
    for index in range(len(theirs) - RUN + 1):
        places.setdefault(tuple(theirs[index:index + RUN]), []).append(index)
    found, index = [], 0
    while index <= len(mine) - RUN:
        longest = 0
        for place in places.get(tuple(mine[index:index + RUN]), ()):
            length = RUN
            while index + length < len(mine) and place + length < len(theirs) and mine[index + length] == theirs[place + length]:
                length += 1
            longest = max(longest, length)
        if longest:
            found.append((index, longest))
        index += longest or 1
    return found


def alike(mine: list[str], theirs: list[str]) -> list[tuple[float, str, str]]:
    """Sentences with their closest one in the source, weighted by how rare a word is."""
    theirs = list(dict.fromkeys(theirs))
    bags = [Counter(words(text)) for text in mine + theirs]
    known = Counter(word for bag in bags for word in bag)
    weights = {word: math.log(1 + len(bags) / count) for word, count in known.items()}
    lengths = [math.sqrt(sum((count * weights[word]) ** 2 for word, count in bag.items())) for bag in bags]
    index: dict[str, list[int]] = {}
    for number in range(len(mine), len(bags)):
        for word in bags[number]:
            index.setdefault(word, []).append(number)
    found = []
    for number, text in enumerate(mine):
        scores: Counter = Counter()
        for word, count in bags[number].items():
            for other in index.get(word, ()):
                scores[other] += count * bags[other][word] * weights[word] ** 2
        if scores:
            other = max(scores, key=lambda key: scores[key] / lengths[key])
            score = scores[other] / lengths[number] / lengths[other]
            if score >= ALIKE:
                found.append((score, text, theirs[other - len(mine)]))
    return found


def compare(text: str, source: str) -> list[str]:
    lines, covered = [], []
    quoted = [" ".join(words(quote)) for quote in QUOTES.findall(text)]
    mine = words(text)
    for start, length in runs(mine, words(source)):
        shared = " ".join(mine[start:start + length])
        note = ", inside quotation marks" if any(shared in quote for quote in quoted) else ""
        lines.append(f"{'CLOSE' if length >= LONG_RUN and not note else 'look'}: {length} equal words{note}: {shared}")
        covered.append(shared)
    for score, sentence, other in alike(sentences(text), sentences(source)):
        if not any(shared in " ".join(words(sentence)) for shared in covered):
            lines.append(f"look: alike {score:.2f}: {sentence[:200]}\n        source: {other[:200]}")
    return lines


def addresses(texts: list[str]) -> list[str]:
    found = dict.fromkeys(match.rstrip(".,;:*`").split("#")[0] for text in texts for match in ADDRESS.findall(text))
    return [address for address in found if _public(address) and not (urllib.parse.urlsplit(address).hostname or "").endswith(OWN_SITE)]


def main(arguments: list[str]) -> int:
    if not arguments or arguments[0].startswith("-"):
        print(__doc__.strip())
        return 2
    path = Path(arguments[0])
    draft = path.read_text(encoding="utf-8")
    texts = [draft]
    research = path.with_name("research.md")
    if research.exists():
        texts.append(research.read_text(encoding="utf-8"))
    compared, missing, hits = 0, [], 0
    for source in dict.fromkeys([*arguments[1:], *addresses(texts)]):
        try:
            if source.startswith(("http://", "https://")):
                content = fetch(source)
            else:
                content = Path(source).read_text(encoding="utf-8")
                content = page_text(content) if source.endswith((".html", ".htm")) else content
        except (OSError, ValueError) as error:
            missing.append(f"{source} ({str(error)[:80]})")
            continue
        if len(words(content)) < 50:
            missing.append(f"{source} (hardly any text; the page may need a browser)")
            continue
        compared += 1
        for code, text in languages(draft).items():
            for line in compare(text, content):
                hits += 1
                print(f"{code}  {source}\n  {line}")
    print(f"\n{compared} sources compared, {hits} passages to look at.")
    if missing:
        print("Not compared:\n  " + "\n  ".join(missing))
    if not hits:
        print("No shared wording found in these sources. That is no proof that the text is original.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
