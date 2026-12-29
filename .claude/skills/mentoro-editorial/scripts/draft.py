#!/usr/bin/env python3
"""
Reads, checks and hands over drafts of the editorial skills. Standard library only.

    draft.py check  draft.md                      form and consistency, no judgement of content
    draft.py stamp  draft.md                      fingerprint for the review report
    draft.py gate   draft.md review.md            may this exact text go into the Studio?
    draft.py js     draft.md review.md [de|en]    the text as a call of the Studio helper
    draft.py json   draft.md review.md            a new guide, prompt or example as a file for the Studio's import

The format is described in references/handover.md.
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import sys
from pathlib import Path

LANGUAGES = ("de", "en")
#: type -> (fields on the "@@ de" block, text blocks)
TYPES = {
    "guide": ({"title", "slug"}, {"intro", "body", "section"}),
    "example": ({"title", "slug", "persona"}, {"intro", "body", "outro"}),
    "prompt": ({"title", "slug"}, {"intro", "body", "outro"}),
    "term": ({"title", "slug", "topic", "short"}, {"body"}),
    "tool": ({"title"}, {"intro", "body"}),
}
WORKFLOW = {"guide", "example", "prompt"}
META = {"type", "record", "categories", "tools", "tags", "sources_checked", "starter",
        "vendor", "website", "pricing_model", "free_tier", "prompt_input", "languages", "slug"}
BOXES = {
    "note": ("not-prose alert my-6 bg-base-200 border border-base-300", "ℹ️"),
    "tip": ("not-prose alert alert-soft alert-info text-base-content my-6", "💡"),
    "warning": ("not-prose alert alert-soft alert-error text-base-content my-6", "⚠️"),
    "example": ("not-prose border border-base-300 bg-base-200 rounded-lg p-4 my-6 space-y-2", ""),
    "takeaway": ("not-prose border border-accent bg-base-100 rounded-lg p-4 my-6 space-y-2", ""),
}
#: Words that promise more than a text can keep. A hint, not an error.
HYPE = re.compile(
    r"\b(revolution\w*|bahnbrechend\w*|game.?changer|mühelos|garantiert|im Handumdrehen|kinderleicht|perfekte?[nrs]?"
    r"|groundbreaking|effortless(?:ly)?|guaranteed|unleash|supercharge|seamless(?:ly)?|cutting.edge)\b", re.IGNORECASE)
#: "Sie" in the middle of a sentence is hardly ever anything but the formal address.
FORMAL = re.compile(r"(?<=[a-zäöüß,] )(Sie|Ihnen|Ihre?[nmrs]?)\b")


class DraftError(Exception):
    pass


# --- reading ------------------------------------------------------------------


def parse(text: str) -> dict:
    text = text.replace("\r\n", "\n")
    head = re.match(r"\A---\n(.*?)\n---\n(.*)\Z", text, re.DOTALL)
    if not head:
        raise DraftError("The draft has to start with a block of settings between two lines '---'.")
    draft = {"meta": _pairs(head[1].split("\n"), "settings"), "de": None, "en": None}
    fence, target, lines = False, None, []
    blocks = []
    for line in head[2].split("\n"):
        if line.startswith("```"):
            fence = not fence
        if line.startswith("@@ ") and not fence:
            target, lines = line[3:].strip(), []
            blocks.append((target, lines))
        elif target is None:
            if line.strip():
                raise DraftError(f"Text before the first '@@' line: {line[:60]!r}")
        else:
            lines.append(line)
    for target, lines in blocks:
        name, _, rest = target.partition(" ")
        if name not in LANGUAGES:
            raise DraftError(f"Unknown language in '@@ {target}'")
        if not rest:
            draft[name] = {"fields": _pairs(lines, f"@@ {name}"), "blocks": {}, "sections": []}
            continue
        if draft[name] is None:
            raise DraftError(f"'@@ {name}' with title and slug has to come before '@@ {target}'")
        kind, _, title = rest.partition(":")
        body = "\n".join(lines).strip("\n")
        if kind == "section":
            draft[name]["sections"].append((title.strip(), body))
        elif kind in draft[name]["blocks"]:
            raise DraftError(f"'@@ {target}' appears twice")
        else:
            draft[name]["blocks"][kind] = body
    return draft


def _pairs(lines, where) -> dict:
    result = {}
    for line in lines:
        if not line.strip():
            continue
        key, colon, value = line.partition(":")
        if not colon:
            raise DraftError(f"{where}: expected 'name: value', found {line[:60]!r}")
        result[key.strip()] = value.strip()
    return result


def names(value: str, separator: str) -> list[str]:
    return [item.strip() for item in (value or "").split(separator) if item.strip()]


# --- Markdown to the HTML the Studio stores -------------------------------------


def inline(text: str) -> str:
    codes = []

    def keep(match):
        codes.append(html.escape(match[1], quote=False))
        return f"\0{len(codes) - 1}\0"

    def link(match):
        outside = ' target="_blank" rel="noopener"' if match[2].startswith("http") else ""
        address = match[2].replace('"', "%22")
        return f'<a href="{address}"{outside}>{match[1]}</a>'

    text = html.escape(re.sub(r"`([^`]+)`", keep, text), quote=False)
    text = re.sub(r"\[([^\]]+)\]\(((?:[^()\s]|\([^()\s]*\))+)\)", link, text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<![\w*])\*([^*\s](?:[^*]*[^*\s])?)\*(?![\w*])", r"<em>\1</em>", text)
    return re.sub(r"\0(\d+)\0", lambda match: f"<code>{codes[int(match[1])]}</code>", text)


_START = re.compile(r"```|:::|#{2,4} |\||- |\d+\. ")


def render(text: str) -> str:
    lines, out, i = text.split("\n"), [], 0

    def end(mark, start):
        for number in range(start, len(lines)):
            if lines[number].strip() == mark:
                return number
        raise DraftError(f"'{mark}' is not closed: {lines[start - 1][:60]!r}")

    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
        elif line.startswith("```"):
            stop = end("```", i + 1)
            out.append("<pre><code>" + html.escape("\n".join(lines[i + 1:stop]), quote=False) + "</code></pre>")
            i = stop + 1
        elif line.startswith(":::"):
            kind, _, title = line[3:].strip().partition(" ")
            if kind not in BOXES:
                raise DraftError(f"Unknown box '{kind}', possible: {', '.join(BOXES)}")
            stop = end(":::", i + 1)
            css, icon = BOXES[kind]
            inner = f'<p class="font-semibold text-base">{inline(title)}</p>' if title else ""
            inner += "".join(f'<p class="text-base">{inline(part)}</p>' for part in lines[i + 1:stop] if part.strip())
            if icon:
                inner = f'<span class="text-2xl">{icon}</span><div class="min-w-0">{inner}</div>'
            out.append(f'<div class="{css}">{inner}</div>')
            i = stop + 1
        elif heading := re.match(r"(#{2,4}) (.+)", line):
            level = len(heading[1])
            out.append(f"<h{level}>{inline(heading[2])}</h{level}>")
            i += 1
        elif line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [cell.strip() for cell in re.split(r"(?<!\\)\|", lines[i].strip().strip("|"))]
                if not all(re.fullmatch(r":?-+:?", cell) for cell in cells):
                    rows.append([cell.replace("\\|", "|") for cell in cells])
                i += 1
            if len({len(row) for row in rows}) != 1:
                raise DraftError(f"Table with rows of different length: {rows[0]}")
            head = "".join(f"<th>{inline(cell)}</th>" for cell in rows[0])
            body = "".join("<tr>" + "".join(f"<td>{inline(cell)}</td>" for cell in row) + "</tr>" for row in rows[1:])
            out.append(f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>")
        elif item := re.match(r"(- |\d+\. )", line):
            tag, pattern = ("ul", r"- ") if item[1] == "- " else ("ol", r"\d+\. ")
            items = []
            while i < len(lines) and (re.match(pattern, lines[i]) or (items and re.match(r"\s+\S", lines[i]))):
                if re.match(pattern, lines[i]):
                    items.append([re.sub(f"^{pattern}", "", lines[i]), []])
                else:
                    items[-1][1].append(lines[i])
                i += 1
            html_items = []
            for first, more in items:
                indent = min((len(part) - len(part.lstrip()) for part in more), default=0)
                nested = render("\n".join(part[indent:] for part in more)) if more else ""
                html_items.append(f"<li>{inline(first)}{nested}</li>")
            out.append(f"<{tag}>{''.join(html_items)}</{tag}>")
        else:
            part = []
            while i < len(lines) and lines[i].strip() and not (part and _START.match(lines[i])):
                part.append(inline(lines[i].strip()))
                i += 1
            out.append("<p>" + "<br>".join(part) + "</p>")
    return "\n".join(out)


# --- checking -------------------------------------------------------------------


def check(draft: dict) -> tuple[list[str], list[str]]:
    errors, hints = [], []
    meta = draft["meta"]
    kind = meta.get("type")
    if kind not in TYPES:
        return [f"type has to be one of {', '.join(TYPES)}"], []
    if unknown := set(meta) - META:
        errors.append(f"unknown settings: {', '.join(sorted(unknown))}")
    if meta.get("record") == "unknown":
        hints.append("record: the number of the existing entry is needed before the text goes into the Studio")
    elif not re.fullmatch(r"new|[1-9]\d*(/[1-9]\d*)?", meta.get("record", "")):
        errors.append("record has to be 'new' or the number of the existing entry (terms: DE/EN)")
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", meta.get("sources_checked", "")):
        errors.append("sources_checked needs the date the facts were checked, YYYY-MM-DD")
    fields, blocks = TYPES[kind]
    for code in LANGUAGES:
        text = draft[code]
        if text is None:
            errors.append(f"{code}: this language is missing")
            continue
        _check_language(code, kind, text, fields, blocks, errors, hints)
    _check_assignments(kind, meta, errors, hints)
    if draft["de"] and draft["en"]:
        _compare(kind, draft, errors, hints)
    return errors, hints


def _texts(text) -> list[tuple[str, str]]:
    return [*text["blocks"].items(), *((f"section {title!r}", body) for title, body in text["sections"])]


def _without_code(text: str) -> str:
    return re.sub(r"```.*?\n```|`[^`]*`", "", text, flags=re.DOTALL)


def _check_language(code, kind, text, fields, blocks, errors, hints):
    if unknown := set(text["fields"]) - fields:
        errors.append(f"{code}: {kind} has no field {', '.join(sorted(unknown))}")
    if unknown := set(text["blocks"]) - blocks:
        errors.append(f"{code}: {kind} has no text {', '.join(sorted(unknown))}")
    if text["sections"] and "section" not in blocks:
        errors.append(f"{code}: only guides have sections")
    title, slug = text["fields"].get("title", ""), text["fields"].get("slug", "")
    if not title:
        errors.append(f"{code}: the title is missing")
    if len(title) > 200 or len(text["fields"].get("persona", "")) > 100:
        errors.append(f"{code}: title (200) or audience (100 characters) is too long")
    if "slug" in fields and not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", slug):
        errors.append(f"{code}: the slug needs lowercase letters, digits and single hyphens, found {slug!r}")
    needed = {"guide": ("intro",), "example": ("intro", "body"), "prompt": ("intro", "body"), "tool": ("intro",)}
    for name in needed.get(kind, ()):
        if not text["blocks"].get(name, "").strip():
            errors.append(f"{code}: the text '{name}' is missing")
    if kind == "term":
        for name in ("topic", "short"):
            if not text["fields"].get(name):
                errors.append(f"{code}: {name} is missing")
        if len(text["fields"].get("short", "")) > 160:
            hints.append(f"{code}: the short definition is long for one line of the list")
    for name, body in _texts(text):
        try:
            render(body)
        except DraftError as error:
            errors.append(f"{code} {name}: {error}")
        plain = _without_code(body)
        for target in re.findall(r"\]\(([^)\s]+)", plain):
            if target.startswith("/") and not target.startswith(f"/{code}/"):
                errors.append(f"{code} {name}: link into the other language: {target}")
            elif "mentoro-ai.com" in target:
                errors.append(f"{code} {name}: internal links start with /{code}/, found {target}")
            elif not re.match(r"/|https?://|#|mailto:", target):
                errors.append(f"{code} {name}: this is not a link: {target}")
        if code == "de" and (found := FORMAL.search(plain)):
            hints.append(f"de {name}: formal address? “…{plain[max(0, found.start() - 30):found.end() + 15]}…”".replace("\n", " "))
        for found in HYPE.finditer(plain):
            hints.append(f"{code} {name}: promises too much? {found[0]!r}")
    if kind == "prompt":
        used = set(re.findall(r"\{\{\s*([^{}]+?)\s*\}\}", text["blocks"].get("body", "")))
        explained = set(re.findall(r"\{\{\s*([^{}]+?)\s*\}\}", text["blocks"].get("outro", "")))
        if used != explained:
            errors.append(f"{code}: placeholders in the prompt and in its explanation differ: {', '.join(sorted(used ^ explained))}")
    if kind == "example":
        whole = " ".join(body for _name, body in _texts(text))
        if len(whole.split()) > 1000:
            hints.append(f"{code}: {len(whole.split())} words; an example has about 900 at most")
        label = r"beispielhaft|illustrativ|getestet" if code == "de" else r"illustrative|tested"
        if not re.search(label, whole, re.IGNORECASE):
            errors.append(f"{code}: the result is not marked as tested or illustrative")


def _check_assignments(kind, meta, errors, hints):
    categories, tags = names(meta.get("categories"), ";"), names(meta.get("tags"), ",")
    if kind in ("guide", "example") and not 1 <= len(categories) <= 2:
        errors.append(f"{kind}: one or two categories, found {len(categories)}")
    if kind == "tool" and not 1 <= len(categories) <= 3:
        errors.append(f"tool: one to three categories, found {len(categories)}")
    if kind in ("prompt", "term") and categories:
        errors.append(f"{kind} has no categories")
    if kind == "prompt" and not 2 <= len(tags) <= 3:
        errors.append(f"prompt: two or three tags, found {len(tags)}")
    if kind != "prompt" and tags:
        errors.append(f"{kind} has no tags")
    if kind in ("term", "tool") and meta.get("tools"):
        errors.append(f"{kind} has no assigned tools")
    if "prompt_input" in meta and (kind != "tool" or meta["prompt_input"] not in ("yes", "some", "no")):
        errors.append("prompt_input is for tools: yes, some or no; leave it out if it is not proven")
    if kind == "example" and not meta.get("tools"):
        hints.append("example without an assigned tool")


def _compare(kind, draft, errors, hints):
    german, english = draft["de"], draft["en"]
    if german["fields"].get("slug") == english["fields"].get("slug") and kind in WORKFLOW:
        errors.append("de and en need different slugs")
    if len(german["sections"]) != len(english["sections"]):
        errors.append(f"sections: de {len(german['sections'])}, en {len(english['sections'])}")
    if set(german["blocks"]) != set(english["blocks"]):
        errors.append(f"texts in one language only: {', '.join(sorted(set(german['blocks']) ^ set(english['blocks'])))}")
    counted = []
    for text in (german, english):
        try:
            whole = "\n".join(render(body) for _name, body in _texts(text))
        except DraftError:
            return
        counts = {tag: len(re.findall(f"<{tag}[ >]", whole)) for tag in ("li", "tr", "h2", "h3", "h4", "pre", "a")}
        counts["placeholders"] = len(set(re.findall(r"\{\{[^{}]+\}\}", whole)))
        # Order and separators differ between the languages, the digits do not.
        counts["figures"] = sorted(re.sub(r"\D", "", n) for n in re.findall(r"\d[\d.,]*", re.sub(r"<[^>]+>", " ", whole)))
        counted.append(counts)
    for name in counted[0]:
        if counted[0][name] == counted[1][name]:
            continue
        if name == "figures":
            german_figures, english_figures = (set(counts[name]) for counts in counted)
            hints.append(f"figures differ: only de {sorted(german_figures - english_figures)}, only en {sorted(english_figures - german_figures)}")
        else:
            (errors if name == "placeholders" else hints).append(f"{name}: de {counted[0][name]}, en {counted[1][name]}")


# --- handing over ----------------------------------------------------------------


def stamp(path: Path) -> str:
    return hashlib.sha256(path.read_text(encoding="utf-8").replace("\r\n", "\n").encode()).hexdigest()[:16]


def gate(path: Path, review: Path) -> list[str]:
    """Why this text may not be transferred. Empty: it may."""
    report = review.read_text(encoding="utf-8")
    status = re.search(r"^status:\s*(\S+)\s*$", report, re.MULTILINE)
    reviewed = re.search(r"^draft:\s*([0-9a-f]{16})\s*$", report, re.MULTILINE)
    reasons = []
    if not status or status[1] != "PASS":
        reasons.append(f"the review says {status[1] if status else 'nothing'}, not PASS")
    if not reviewed or reviewed[1] != stamp(path):
        reasons.append("the review belongs to another version of the text; it has to be reviewed again")
    if not re.search(r"^## Eigenständigkeit[ \t]*\n+(?!#)\S", report, re.MULTILINE):
        reasons.append("the review does not say whether the text was compared with its sources (section Eigenständigkeit)")
    draft = parse(path.read_text(encoding="utf-8"))
    if draft["meta"].get("record") == "unknown":
        reasons.append("the number of the existing entry is missing (record)")
    return reasons + check(draft)[0]


def payload(draft: dict, code: str) -> dict:
    meta, text = draft["meta"], draft[code]
    data = {
        "type": meta["type"], "record": meta["record"], "language": code, **text["fields"],
        **{name: render(body) for name, body in text["blocks"].items()},
        "categories": names(meta.get("categories"), ";"), "tools": names(meta.get("tools"), ";"),
        "tags": names(meta.get("tags"), ","),
    }
    if meta["type"] == "guide":
        data["sections"] = [{"title": title, "body": render(body)} for title, body in text["sections"]]
        if "starter" in meta:
            data["starter"] = meta["starter"] == "yes"
    if meta["type"] == "tool":
        data |= {name: meta[name] for name in ("slug", "vendor", "website", "pricing_model", "free_tier", "prompt_input", "languages") if name in meta}
    return data


def entry(draft: dict) -> dict:
    """Both languages as one file for "Import an entry" in the Studio (studio/entry.schema.json)."""
    kind = draft["meta"]["type"]
    if kind not in WORKFLOW or draft["meta"]["record"] != "new":
        raise DraftError("Only for new guides, prompts and examples. A change needs the number and the state from the export of the Studio.")
    german, english = (payload(draft, code) for code in LANGUAGES)
    texts = ("title", "slug", "persona", "intro", "body", "outro")
    data = {"format": "mentoroai-studio-entry", "version": 1, "type": kind, "account": "Mentoro AI", "tools": german["tools"]}
    data |= {"tags": german["tags"]} if kind == "prompt" else {"categories": german["categories"]}
    data |= {text["language"]: {name: text[name] for name in texts if name in text} for text in (german, english)}
    if kind == "guide":
        data |= {"starter": german["starter"]} if "starter" in german else {}
        data["sections"] = [{"de": one, "en": two} for one, two in zip(german["sections"], english["sections"])]
    return data


def main(arguments: list[str]) -> int:
    if len(arguments) < 2 or arguments[0] not in ("check", "stamp", "gate", "js", "json"):
        print(__doc__)
        return 2
    command, path = arguments[0], Path(arguments[1])
    try:
        if command == "stamp":
            print(stamp(path))
            return 0
        draft = parse(path.read_text(encoding="utf-8"))
        if command == "check":
            errors, hints = check(draft)
            for text in errors:
                print("ERROR", text)
            for text in hints:
                print("HINT ", text)
            print(f"{len(errors)} errors, {len(hints)} hints, draft: {stamp(path)}")
            return 1 if errors else 0
        if len(arguments) < 3:
            raise DraftError("the review report is missing")
        if reasons := gate(path, Path(arguments[2])):
            for text in reasons:
                print("REFUSED", text, file=sys.stderr)
            return 1
        if command == "gate":
            print(f"OK {stamp(path)}")
            return 0
        if command == "json":
            print(json.dumps(entry(draft), ensure_ascii=False, indent=2))
            return 0
        for code in arguments[3:] or LANGUAGES:
            data = json.dumps(payload(draft, code), ensure_ascii=False)
            print(f"MentoroStudio.load({data});")
        return 0
    except (DraftError, OSError, KeyError) as error:
        print("ERROR", error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
