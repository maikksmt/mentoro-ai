"""
Content payloads as something a person can read and compare.

A payload (:mod:`core.editorial_payload`) becomes a flat list of labelled
blocks per language. The review page, the version history and "what changed
since publication" all show these blocks; :func:`compare` turns two such lists
into changes.
"""
from __future__ import annotations

import html
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from django.utils.translation import gettext as _

from catalog.models import Category, Tool
from core.richtext.blueprints import count_placeholders, undescribed_images

RICHTEXT = {"intro", "body", "outro", "teaser", "summary", "pros", "cons", "special"}


@dataclass(frozen=True)
class Block:
    #: stable across versions, so the same part is compared with itself
    key: str
    label: str
    #: "title", "text", "html" or "list"
    kind: str
    value: object
    #: heading the block belongs to ("Section 2: ..."), for display only
    group: str = ""


@dataclass
class Change:
    label: str
    group: str
    #: "added", "removed", "changed" or "format"
    kind: str
    #: ``("same" | "ins" | "del" | "gap", text)``
    segments: list[tuple[str, str]] = field(default_factory=list)


def languages_of(payload: dict) -> list[str]:
    return [row["language_code"] for row in payload["translations"]]


def build_document(payload: dict, language: str) -> list[Block]:
    """The content in exactly ``language``. What has no text there is absent
    or marked as untranslated - never filled from another language."""
    return list(_blocks(payload, language, _Names(payload)))


def placeholder_places(payload: dict) -> list[tuple[str, str, int]]:
    """Where example texts of a blueprint are left: language, field, number."""
    return _places(payload, count_placeholders)


def undescribed_image_places(payload: dict) -> list[tuple[str, str, int]]:
    """Where images without a description are: language, field, number."""
    return _places(payload, lambda text: len(undescribed_images(text)))


def _places(payload: dict, count_in: Callable[[str], int]) -> list[tuple[str, str, int]]:
    return [
        (language, " · ".join(filter(None, (block.group, block.label))), count)
        for language in languages_of(payload)
        for block in build_document(payload, language)
        if block.kind == "html" and (count := count_in(block.value))
    ]


def _labels() -> dict:
    return {
        "title": _("Title"),
        "slug": _("Web address"),
        "persona": _("Audience"),
        "intro": _("Introduction"),
        "body": _("Main text"),
        "outro": _("Closing"),
        "teaser": _("Short text"),
        "label": _("Heading"),
        "summary": _("Summary"),
        "pros": _("Strengths"),
        "cons": _("Weaknesses"),
        "special": _("Special features"),
    }


class _Names:
    """Names for all ids in a payload, resolved with one query per model."""

    def __init__(self, payload: dict):
        tools = {*payload.get("tools", ()), *(e["tool"] for e in payload.get("entries", ()))}
        self.tools = _names(Tool, tools)
        self.categories = _names(Category, payload.get("categories", ()))


def _names(model, pks) -> dict[int, str]:
    if not pks:
        return {}
    rows = model.objects.filter(pk__in=pks).prefetch_related("translations")
    return {row.pk: str(row) for row in rows}


def _text_for(translations: list[dict], language: str) -> dict | None:
    return next((row for row in translations if row["language_code"] == language), None)


def _blocks(payload: dict, language: str, names: _Names) -> Iterator[Block]:
    labels = _labels()
    text = _text_for(payload["translations"], language) or {}
    yield from _text_blocks("root", text, ("title", "persona", "intro", "body", "outro"), labels)

    sections = payload.get("sections", ())
    if len(sections) > 1:
        yield Block(
            "order:sections", _("Order of sections"), "list",
            [_title_in(section, language) for section in sections],
        )
    for number, section in enumerate(sections, start=1):
        key = f"section:{section['id'] or number}"
        group = _("Section %(number)s") % {"number": number}
        yield from _child_blocks(key, group, section, language, ("title", "body"), labels)
        for item_number, item in enumerate(section.get("items", ()), start=1):
            item_key = f"{key}:item:{item['id'] or item_number}"
            item_group = _("%(section)s, link %(number)s") % {"section": group, "number": item_number}
            yield from _child_blocks(item_key, item_group, item, language, ("title", "teaser"), labels)
            yield Block(f"{item_key}:target", _("Target"), "text", _target(item), item_group)
            if not item["is_published"]:
                yield Block(f"{item_key}:hidden", _("Visibility"), "text", _("hidden"), item_group)

    entries = payload.get("entries", ())
    if len(entries) > 1:
        yield Block(
            "order:entries", _("Order of tools"), "list",
            [names.tools.get(entry["tool"], _("deleted tool")) for entry in entries],
        )
    for entry in entries:
        yield from _child_blocks(
            f"entry:{entry['tool']}", names.tools.get(entry["tool"], _("deleted tool")),
            entry, language, ("label", "summary", "pros", "cons", "special"), labels,
        )

    if "tools" in payload:
        yield _list_block("tools", _("AI tools"), payload["tools"], names.tools)
    if "categories" in payload:
        yield _list_block("categories", _("Categories"), payload["categories"], names.categories)
    if "tags" in payload:
        yield Block("tags", _("Tags"), "list", payload["tags"])
    if payload.get("is_starter"):
        yield Block("starter", _("Starter guide"), "text", _("yes"))
    if text.get("slug"):
        yield Block("root:slug", labels["slug"], "text", text["slug"])


def _text_blocks(key, text, fields, labels, group="") -> Iterator[Block]:
    for name in fields:
        value = text.get(name) or ""
        if value.strip():
            kind = "title" if name == "title" else "html" if name in RICHTEXT else "text"
            yield Block(f"{key}:{name}", labels[name], kind, value, group)


def _child_blocks(key, group, child, language, fields, labels) -> Iterator[Block]:
    if "translations" not in child:
        yield Block(f"{key}:unrecorded", _("Note"), "text", _("not recorded in this version"), group)
        return
    text = _text_for(child["translations"], language)
    if text is None:
        yield Block(f"{key}:missing", _("Note"), "text", _("not translated yet"), group)
        return
    yield from _text_blocks(key, text, fields, labels, group)


def _title_in(child: dict, language: str) -> str:
    text = _text_for(child.get("translations", ()), language)
    return text["title"] if text else _("(not translated)")


def _target(item: dict) -> str:
    if item["url"]:
        return item["url"]
    from guides.models import GuideItem

    target = GuideItem(content_type_id=item["content_type"], object_id=item["object_id"])
    obj = target.content_object
    return str(obj) if obj is not None else _("no longer available")


def _list_block(key, label, pks, names) -> Block:
    return Block(key, label, "list", sorted(names[pk] for pk in pks if pk in names))


# --- comparing ---------------------------------------------------------------


def compare(before: list[Block], after: list[Block]) -> list[Change]:
    """Differences in reading order of ``after``; removed parts come last."""
    old = {block.key: block for block in before}
    new = {block.key: block for block in after}
    changes = []
    for block in after:
        previous = old.get(block.key)
        if previous is None:
            if text := plain_text(block):
                changes.append(Change(block.label, block.group, "added", [("ins", text)]))
        elif previous.value != block.value:
            was, now = plain_text(previous), plain_text(block)
            if was == now:
                changes.append(Change(block.label, block.group, "format"))
            else:
                changes.append(Change(block.label, block.group, "changed", _segments(was, now)))
    for block in before:
        if block.key not in new and (text := plain_text(block)):
            changes.append(Change(block.label, block.group, "removed", [("del", text)]))
    return changes


_BLOCK_END = re.compile(r"<br\s*/?>|</(?:p|h[1-6]|li|tr|div|blockquote|pre|figcaption|section)>", re.IGNORECASE)
_TAG = re.compile(r"<[^>]*>")


def plain_text(block: Block) -> str:
    if block.kind == "list":
        return "\n".join(block.value)
    if block.kind != "html":
        return str(block.value)
    text = html.unescape(_TAG.sub("", _BLOCK_END.sub("\n", block.value)))
    lines = (" ".join(line.split()) for line in text.splitlines())
    return "\n".join(line for line in lines if line)


def _segments(before: str, after: str) -> list[tuple[str, str]]:
    """Line by line first, then word by word inside changed lines - fast for
    long texts and readable for small edits. Long unchanged stretches shrink
    to a gap."""
    old, new = before.splitlines(), after.splitlines()
    result: list[tuple[str, str]] = []
    for op, a1, a2, b1, b2 in SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if op == "equal":
            result += _context(old[a1:a2])
        elif op == "replace":
            result += _word_segments("\n".join(old[a1:a2]), "\n".join(new[b1:b2]))
            result.append(("same", "\n"))
        else:
            kind, lines = ("del", old[a1:a2]) if op == "delete" else ("ins", new[b1:b2])
            result += [(kind, "\n".join(lines)), ("same", "\n")]
    return result


def _context(lines: list[str]) -> list[tuple[str, str]]:
    if len(lines) <= 3:
        return [("same", "\n".join(lines) + "\n")]
    return [("same", lines[0] + "\n"), ("gap", "…"), ("same", lines[-1] + "\n")]


def _word_segments(before: str, after: str) -> list[tuple[str, str]]:
    old, new = re.findall(r"\s+|\S+", before), re.findall(r"\s+|\S+", after)
    result = []
    for op, a1, a2, b1, b2 in SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if op == "equal":
            result.append(("same", "".join(old[a1:a2])))
            continue
        if a1 != a2:
            result.append(("del", "".join(old[a1:a2])))
        if b1 != b2:
            result.append(("ins", "".join(new[b1:b2])))
    return result
