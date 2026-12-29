"""
The file format of the Studio's import and export: reading it strictly.

``entry.schema.json`` is the definition. This module checks a file against it,
with the few JSON Schema keywords that file uses, so that no further package is
needed. What it returns has the right shape and nothing else; whether it can be
stored is decided by :mod:`studio.entry_import`.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from django.utils.translation import gettext as _

from studio.state import CONTENT_LANGUAGES, language_name

FORMAT, VERSION = "mentoroai-studio-entry", 1
MAX_BYTES = 1024 * 1024

_JSON_TYPES = {"object": dict, "array": list, "string": str, "integer": int, "boolean": bool}


@dataclass(frozen=True)
class Problem:
    """One thing to correct, and where it is."""

    message: str
    field: str = ""
    #: name of the field as the Studio shows it
    label: str = ""
    language: str = ""
    #: numbers as a person counts, 0: not inside one
    section: int = 0
    link: int = 0

    @classmethod
    def at(cls, path: tuple, message: str) -> Problem:
        """``path`` leads through the file, e.g. ``("sections", 0, "de", "title")``."""

        def number_after(name):
            follows = path[path.index(name) + 1:][:1] if name in path else ()
            return follows[0] + 1 if follows and isinstance(follows[0], int) else 0

        names = [step for step in path if isinstance(step, str)]
        return cls(
            message, field=names[-1] if names else "",
            language=next((step for step in names if step in CONTENT_LANGUAGES), ""),
            section=number_after("sections"), link=number_after("links"),
        )

    @property
    def place(self) -> str:
        parts = [str(language_name(self.language))] if self.language else []
        if self.section:
            parts.append(_("Section %(number)s") % {"number": self.section})
        if self.link:
            parts.append(_("Link %(number)s") % {"number": self.link})
        if (label := self.label or self.field) and self.field != self.language:
            parts.append(str(label))
        return " · ".join(parts)

    def as_json(self) -> dict:
        found = {"message": str(self.message), "place": self.place, "field": self.field, "language": self.language,
                 "section": self.section, "link": self.link}
        return {name: value for name, value in found.items() if value}


class FormatError(Exception):
    def __init__(self, problems: list[Problem]):
        self.problems = problems
        super().__init__("; ".join(problem.message for problem in problems))


@cache
def schema() -> dict:
    return json.loads(Path(__file__).with_name("entry.schema.json").read_text(encoding="utf-8"))


def read(content: bytes | str) -> dict:
    """The entry in ``content``, or :class:`FormatError`."""
    try:
        if isinstance(content, bytes):
            content = content.decode("utf-8-sig")
        entry = json.loads(content, object_pairs_hook=_unique, parse_constant=_no_constant)
    except (ValueError, RecursionError) as error:
        repeated = isinstance(error, _Repeated)
        message = (
            _("“%(name)s” appears twice in the same place.") % {"name": error.args[0]}
            if repeated else _("This is not a valid JSON file: %(detail)s") % {"detail": _detail(error)}
        )
        raise FormatError([Problem(message)]) from error
    problems = list(_check(entry, schema(), ()))
    if problems:
        raise FormatError(problems[:50])
    return entry


class _Repeated(ValueError):
    pass


def _unique(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise _Repeated(name[:100])
        result[name] = value
    return result


def _no_constant(name):
    raise ValueError(name)


def _detail(error) -> str:
    if isinstance(error, json.JSONDecodeError):
        return _("line %(line)s, column %(column)s") % {"line": error.lineno, "column": error.colno}
    return _("it cannot be read")


def _check(value, rule: dict, path: tuple):
    if "$ref" in rule:
        rule = schema()["$defs"][rule["$ref"].rpartition("/")[2]]
    if "enum" in rule:
        # `True == 1` in Python, not in JSON.
        if isinstance(value, bool) or value not in rule["enum"]:
            yield Problem.at(path, _("Possible here: %(values)s.") % {"values": ", ".join(map(str, rule["enum"]))})
        return
    names = [rule["type"]] if isinstance(rule["type"], str) else rule["type"]
    if not any(_is(value, name) for name in names):
        yield Problem.at(path, _("Expected here: %(types)s.") % {"types": ", ".join(names)})
        return
    if isinstance(value, dict):
        for name in rule.get("required", ()):
            if name not in value:
                yield Problem.at((*path, name), _("This is missing."))
        for name, child in value.items():
            if name in rule["properties"]:
                yield from _check(child, rule["properties"][name], (*path, name))
            else:
                yield Problem.at((*path, name[:100]), _("There is no such field here."))
    elif isinstance(value, list):
        if len(value) > rule["maxItems"]:
            yield Problem.at(path, _("At most %(number)s are possible.") % {"number": rule["maxItems"]})
            return
        for index, child in enumerate(value):
            yield from _check(child, rule["items"], (*path, index))
    elif isinstance(value, str):
        if len(value) > rule.get("maxLength", len(value)):
            yield Problem.at(path, _("At most %(number)s characters are possible.") % {"number": rule["maxLength"]})
        if "\0" in value or any("\ud800" <= sign <= "\udfff" for sign in value):
            yield Problem.at(path, _("The text contains a character that cannot be stored."))
    elif not isinstance(value, bool) and not rule.get("minimum", value) <= value <= rule.get("maximum", value):
        yield Problem.at(path, _("This number is not possible."))


def _is(value, name: str) -> bool:
    if name == "integer" and isinstance(value, bool):
        return False
    return isinstance(value, _JSON_TYPES[name])
