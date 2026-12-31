#!/usr/bin/env python
"""Builds assets/css/tokens.css from assets/css/tokens.json, the only source of the values of the design.

    python scripts/build_tokens.py           write
    python scripts/build_tokens.py --check   only compare; fails if the file differs

Needs nothing but Python. The format is described in docs/DESIGN_TOKENS.md.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

FOLDER = Path(__file__).resolve().parent.parent / "assets/css"
SOURCE = FOLDER / "tokens.json"
TARGET = FOLDER / "tokens.css"
THEMES = ("light", "dark")
#: Where a group goes: into the stylesheet, into picture files or into media queries.
OUTPUTS = ("css", "files", "media")
#: Without JavaScript the page has no data-theme and stays light.
SELECTORS = {
    "light": 'html:is([data-theme="mentoroai-light"], :not([data-theme]))',
    "dark": 'html[data-theme="mentoroai-dark"]',
}
HEAD = "/* Built from tokens.json by scripts/build_tokens.py. Change the source, not this file. */"
_REFERENCE = re.compile(r"\{([a-z0-9-]+)(?:\.(light|dark))?\}")
_COLOUR = re.compile(r"#[0-9a-f]{6}")


class TokenError(ValueError):
    pass


def load(path: Path = SOURCE) -> dict:
    """The source, checked: each name once, each entry complete, no reference to nothing or in a circle."""
    def unique(pairs):
        keys = [key for key, _ in pairs]
        if twice := sorted({key for key in keys if keys.count(key) > 1}):
            raise TokenError(f"twice: {', '.join(twice)}")
        return dict(pairs)

    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)
    names = [name for group in data["groups"].values() for name in group["tokens"]]
    if twice := sorted({name for name in names if names.count(name) > 1}):
        raise TokenError(f"in two groups: {', '.join(twice)}")
    for key, group in data["groups"].items():
        if group.get("output") not in OUTPUTS or not group.get("title") or not group["tokens"]:
            raise TokenError(f"group {key} needs title, output ({', '.join(OUTPUTS)}) and tokens")
        for name, token in group["tokens"].items():
            _check(name, token)
    resolve(data)
    return data


def _check(name: str, token: dict) -> None:
    if not re.fullmatch(r"[a-z][a-z0-9]*(-[a-z0-9]+)*", name):
        raise TokenError(f"{name}: only small letters, digits and hyphens")
    texts = list(token.values())
    if set(token) not in ({"value", "use"}, {"light", "dark", "use"}) or not all(isinstance(t, str) and t.strip() for t in texts):
        raise TokenError(f"{name}: either value or light and dark, and use, none of them empty")
    values = "".join(text for field, text in token.items() if field != "use")
    if any(mark in values for mark in ("\n", ";", "/*")):
        raise TokenError(f"{name}: a value is one line without semicolon and comment")


def resolve(data: dict) -> dict[str, dict[str, str]]:
    """Name -> {"light": value, "dark": value}. {name} means the same theme, {name.light} exactly that one."""
    known = {name: token for group in data["groups"].values() for name, token in group["tokens"].items()}

    def value(name: str, theme: str, way: tuple = ()) -> str:
        if name not in known:
            raise TokenError(f"{way[-1][0]} refers to {name}, which does not exist")
        if (name, theme) in way:
            raise TokenError(f"reference in a circle: {' > '.join(step for step, _ in (*way, (name, theme)))}")
        raw = known[name].get("value", known[name].get(theme))
        found = _REFERENCE.sub(lambda match: value(match[1], match[2] or theme, (*way, (name, theme))), raw)
        if "{" in found or "}" in found:
            raise TokenError(f"{name}: reference not understood: {raw}")
        return found

    return {name: {theme: value(name, theme) for theme in THEMES} for name in known}


def stylesheet(data: dict) -> str:
    """What is the same in both themes stands once in :root, everything else per theme."""
    values = resolve(data)
    blocks: dict[str, list[str]] = {"both": [], "light": [], "dark": []}
    for group in data["groups"].values():
        if group["output"] != "css":
            continue
        same = [name for name in group["tokens"] if values[name]["light"] == values[name]["dark"]]
        different = [name for name in group["tokens"] if name not in same]
        for block, theme, names in (("both", "light", same), ("light", "light", different), ("dark", "dark", different)):
            if names:
                lines = [f"    --{name}: {values[name][theme]};" for name in names]
                blocks[block].append("\n".join([f"    /* {group['title']} */", *lines]))
    selectors = {"both": ":root", **SELECTORS}
    rules = [selectors[block] + " {\n" + "\n\n".join(parts) + "\n}" for block, parts in blocks.items()]
    return "\n\n".join([HEAD, *rules]) + "\n"


def contrast(first: str, second: str) -> float:
    """Contrast after WCAG 2.2 between two colours of the form #rrggbb."""
    def luminance(colour: str) -> float:
        if not _COLOUR.fullmatch(colour):
            raise TokenError(f"{colour}: contrasts need #rrggbb")
        parts = (int(colour[place:place + 2], 16) / 255 for place in (1, 3, 5))
        red, green, blue = (part / 12.92 if part <= 0.04045 else ((part + 0.055) / 1.055) ** 2.4 for part in parts)
        return 0.2126 * red + 0.7152 * green + 0.0722 * blue

    light, dark = sorted((luminance(first), luminance(second)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def main(arguments: list[str]) -> str | None:
    """Returns what went wrong, or None."""
    if arguments not in ([], ["--check"]):
        return __doc__
    try:
        fresh = stylesheet(load())
    except (TokenError, json.JSONDecodeError) as error:
        return f"{SOURCE.name}: {error}"
    if not arguments:
        TARGET.write_text(fresh, encoding="utf-8")
    elif not TARGET.exists() or TARGET.read_text(encoding="utf-8") != fresh:
        return f"{TARGET.name} does not match {SOURCE.name}: run scripts/build_tokens.py"
    return None


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
