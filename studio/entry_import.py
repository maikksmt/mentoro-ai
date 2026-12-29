"""
Taking over one prepared entry with both languages, and handing one out.

The import is a second way to fill in the editor's forms, not a second way to
store content: texts, settings, sections and links run through
:class:`studio.forms.content.ContentEditor`, saving through
``core.editorial_content``, submitting through ``core.editorial_workflow``.
Permissions, conflict check, versions and the published page therefore behave
exactly as in the editor. This module adds what a prepared entry needs:

* both languages, and the submission if wanted, succeed together or not at all;
* an entry that exists already is reported instead of created twice, and the
  same import once more - after a lost answer, say - writes nothing;
* a change needs the state it is based on, leaves alone what it does not name,
  and removes a section only if told to.

It can save a draft and submit it. Approving, publishing, planning, archiving
and deleting are not reachable from here, whatever role the account has.
"""
from __future__ import annotations

import difflib
import re
from collections import defaultdict
from dataclasses import dataclass, field, replace
from enum import StrEnum

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import QueryDict
from django.urls import reverse
from django.utils import translation
from django.utils.translation import gettext as _
from taggit.models import Tag

from catalog.models import Category, Tool
from core.editorial_actions import EditorialAction
from core.editorial_content import ContentConflict, content_token, creating, editing
from core.editorial_payload import build_editorial_payload, editorial_fingerprint
from core.editorial_workflow import WorkflowRefused, perform, workflow_token
from studio.content_types import content_type_for, get_content_type
from studio.documents import (
    build_document,
    compare,
    languages_of,
    placeholder_places,
    undescribed_image_places,
)
from studio.entry_format import FORMAT, VERSION, Problem
from studio.forms.content import (
    _SETTINGS_LABELS,
    EDITORS,
    LABELS,
    LINK_MODELS,
    ContentEditor,
    link_title,
    public_link_targets,
)
from studio.messages import REFUSED, planned_date
from studio.state import CONTENT_LANGUAGES, best_title
from studio.templatetags.studio import person

#: type in the file -> key of the content type
TYPES = {"guide": "guides", "prompt": "prompts", "example": "usecases"}
_TYPE_OF = {key: name for name, key in TYPES.items()}
#: field in the file -> field of the settings form
_SETTINGS = {"categories": "categories", "tools": "tools", "tags": "tags", "starter": "is_starter"}
_LINK_KINDS = {**{kind: kind for kind in LINK_MODELS if kind != "usecase"}, "example": "usecase"}
_LINK = re.compile(rf"\A({'|'.join(_LINK_KINDS)}):([1-9][0-9]{{0,8}})\Z")


class Mode(StrEnum):
    CHECK = "check"
    DRAFT = "draft"
    SUBMIT = "submit"


@dataclass(frozen=True)
class Match:
    """An entry that stands in the way of a new one."""

    title: str
    status: str = ""
    #: only for entries the account may open
    id: int | None = None
    url: str = ""

    def as_json(self) -> dict:
        return {name: value for name, value in vars(self).items() if value}


class ImportRefused(Exception):
    """Nothing was stored. ``code`` is for programs, the rest for people."""

    def __init__(self, code: str, message: str = "", *, problems=(), matches=(), status=422, **facts):
        self.code, self.message, self.status = code, message, status
        self.problems, self.matches, self.facts = _named(problems), list(matches), facts
        super().__init__(message or code)


@dataclass
class Outcome:
    """What was stored, or would be. Plain values: after a check the rows it
    describes are gone again."""

    #: "created", "changed", "unchanged" or "exists"
    result: str
    type: str
    title: str
    status: str
    author: str
    status_before: str = ""
    id: int | None = None
    token: str = ""
    planned: str = ""
    new_tags: list[str] = field(default_factory=list)
    addresses: dict[str, str] = field(default_factory=dict)
    #: after a check: why it could be saved but not submitted
    not_submittable: str = ""
    #: ``(language, changes)`` for the page that shows a check
    comparisons: list = field(default_factory=list)

    def as_json(self) -> dict:
        return {name: value for name, value in vars(self).items() if name != "comparisons"}


class _Checked(Exception):
    """Internal: undo everything, the answer is known."""


# --- importing ------------------------------------------------------------------


def import_entry(entry: dict, *, actor, mode: Mode, reopen: bool = False) -> Outcome:
    """
    Store ``entry`` (from :func:`studio.entry_format.read`) for ``actor``.

    ``Mode.CHECK`` saves and submits as well and then takes everything back.
    So it cannot promise what saving would refuse.
    """
    if (expected := entry.get("account", "").strip()) and expected != person(actor):
        raise ImportRefused(
            "account",
            _("The file is meant for the account “%(expected)s”, but “%(actual)s” is signed in.")
            % {"expected": expected, "actual": person(actor)},
            status=403, account=person(actor),
        )
    spec = get_content_type(TYPES[entry["type"]])
    if problems := _wrong_fields(entry, spec.model):
        raise ImportRefused("invalid", problems=problems)
    work = _change if "id" in entry else _create
    reopen = reopen or entry.get("reopen", False)
    try:
        return _run(work, entry, spec, actor, mode, reopen)
    except IntegrityError:
        # Somebody saved the same address in this very moment. Now it is there
        # to be found, and the second look can say so.
        return _run(work, entry, spec, actor, mode, reopen)


def _run(work, entry, spec, actor, mode, reopen) -> Outcome:
    outcome = None
    try:
        with transaction.atomic():
            outcome = work(entry, spec, actor, mode, reopen)
            if mode == Mode.CHECK:
                raise _Checked
    except _Checked:
        if outcome.result == "created":
            outcome.id, outcome.token, outcome.addresses = None, "", {}
    return outcome


def _create(entry, spec, actor, mode, _reopen) -> Outcome:
    if problems := _incomplete(entry):
        raise ImportRefused("invalid", problems=problems)
    entry = _complete(entry, spec.model)
    if found := _existing(entry, spec, actor):
        return found
    new_tags = _new_tags(entry)
    with creating(spec.model, actor=actor, comment="imported") as session:
        if problems := _write(session.obj, entry):
            session.discard()
    if problems:
        raise ImportRefused("invalid", problems=problems)
    obj = _fresh(session.obj)
    if mode == Mode.SUBMIT:
        obj = _submit(obj, actor)
    return _outcome("created", obj, new_tags=new_tags, **_checked(None, obj, actor, mode))


def _change(entry, spec, actor, mode, reopen) -> Outcome:
    obj = spec.model._default_manager.filter(pk=entry["id"]).first()
    if obj is None or not actor.has_perm("content.manage", obj):
        raise ImportRefused(
            "not_found", _("There is no entry with the number %(number)s that you may change.") % {"number": entry["id"]},
            status=404,
        )
    if obj.status == "archived":
        raise ImportRefused("archived", _("This entry is archived. Bring it back as a draft first."), status=409)
    before = build_editorial_payload(obj)
    new_tags = _new_tags(entry)
    try:
        with editing(obj, actor=actor, comment="imported", expected_token=entry["token"]) as session:
            if problems := _write(session.obj, entry):
                session.discard()
    except ContentConflict:
        if _is_stored(obj, entry, actor):
            return _outcome("unchanged", _fresh(obj))
        raise ImportRefused(
            "conflict",
            _("Somebody has changed this entry since the file was made. Nothing was overwritten. "
              "Please export the current version and apply your changes to it."),
            status=409, id=obj.pk,
        ) from None
    if problems:
        raise ImportRefused("invalid", problems=problems)
    previous = session.previous_status
    if session.changed and previous in ("review", "approved") and not reopen:
        planned = planned_date(obj) if obj.publish_at else ""
        message = (
            _("This version is waiting for review. Changing it takes that back, so this needs your explicit consent.")
            if previous == "review" else
            _("This version is approved. Changing it takes that back, so this needs your explicit consent.")
        )
        if planned:
            message += " " + _("It is planned for %(date)s and would not go online then without a new approval.") % {"date": planned}
        raise ImportRefused("reopen", message, status=409, id=obj.pk, status_now=previous, planned=planned)
    obj = _fresh(obj)
    if mode == Mode.SUBMIT and obj.status != "review":
        obj = _submit(obj, actor)
    return _outcome(
        "changed" if session.changed else "unchanged", obj,
        status_before=previous, new_tags=new_tags, **_checked(before, obj, actor, mode),
    )


def _submit(obj, actor):
    try:
        return perform(obj, EditorialAction.SUBMIT_FOR_REVIEW, actor=actor, token=workflow_token(obj))
    except WorkflowRefused as refused:
        payload = build_editorial_payload(obj)
        problems = [
            Problem(message, label=place, language=language, field="text")
            for places, message in (
                (placeholder_places, _("An example from a blueprint is still in the text.")),
                (undescribed_image_places, _("An image has no description.")),
            )
            for language, place, _count in places(payload)
        ]
        raise ImportRefused(str(refused.reason), str(REFUSED[refused.reason]), problems=problems, status=409) from refused


# --- what the file has to contain -------------------------------------------------


def _named(problems: list[Problem]) -> list[Problem]:
    """With the names a person knows from the editor."""
    labels = {**LABELS, **{name: _SETTINGS_LABELS[setting] for name, setting in _SETTINGS.items()}, "sections": _("Sections"), "to": _("Target")}
    return [problem if problem.label else replace(problem, label=labels.get(problem.field, "")) for problem in problems]


def _wrong_fields(entry, model) -> list[Problem]:
    """Fields the format knows, but not for this kind of content or occasion."""
    editor = EDITORS[model]
    texts, settings = set(editor.text._meta.fields), set(editor.settings._meta.fields)
    problems = [
        Problem.at((name,), _("This kind of content has no such field."))
        for name, setting in _SETTINGS.items() if name in entry and setting not in settings
    ]
    if not hasattr(model, "sections"):
        problems += [Problem.at((name,), _("Only guides have sections.")) for name in ("sections", "remove_sections") if name in entry]
    for code in CONTENT_LANGUAGES:
        problems += [Problem.at((code, name), _("This kind of content has no such field.")) for name in entry.get(code, {}) if name not in texts]
    if "id" in entry and not entry.get("token"):
        problems.append(Problem.at(("token",), _("A change needs the state it is based on. Export the entry and use its token.")))
    if "id" not in entry:
        if "token" in entry:
            problems.append(Problem.at(("id",), _("The number of the entry is missing.")))
        problems += [
            Problem.at(path, _("A new entry has no stored parts yet."))
            for path in _stored_parts(entry)
        ]
    return problems


def _stored_parts(entry):
    if "remove_sections" in entry:
        yield ("remove_sections",)
    for index, section in enumerate(entry.get("sections", ())):
        yield from (("sections", index, name) for name in ("id", "remove_links") if name in section)
        for number, link in enumerate(section.get("links", ())):
            if "id" in link:
                yield ("sections", index, "links", number, "id")


def _incomplete(entry) -> list[Problem]:
    """What a new entry lacks. Everything else is up to the forms."""
    problems = []
    for code in CONTENT_LANGUAGES:
        if code not in entry:
            problems.append(Problem.at((code,), _("This language is missing. A new entry needs both.")))
            continue
        problems += [
            Problem.at((code, name), _("This is missing."))
            for name in ("title", "slug") if not entry[code].get(name, "").strip()
        ]
    return problems + _untranslated(entry.get("sections", ()), CONTENT_LANGUAGES)


def _untranslated(sections, languages) -> list[Problem]:
    """New sections and links need a text in every language of the entry."""
    problems = []
    for index, section in enumerate(sections):
        parts = [(("sections", index), section)]
        parts += [(("sections", index, "links", number), link) for number, link in enumerate(section.get("links", ()))]
        problems += [
            Problem.at((*path, code), _("This language is missing."))
            for path, part in parts if "id" not in part
            for code in languages if code not in part
        ]
    return problems


def _complete(entry, model) -> dict:
    """Every field named, so that nothing depends on what is stored."""
    editor = EDITORS[model]
    entry = dict(entry)
    for name, setting in _SETTINGS.items():
        if setting in editor.settings._meta.fields:
            entry.setdefault(name, False if name == "starter" else [])
    for code in CONTENT_LANGUAGES:
        entry[code] = {**dict.fromkeys(editor.text._meta.fields, ""), **entry[code]}
    if hasattr(model, "sections"):
        entry["sections"] = [
            {**section, **{code: {"title": "", "body": "", **section[code]} for code in CONTENT_LANGUAGES},
             "links": [
                 {"to": "", "shown": True, **link, **{code: {"title": "", "teaser": "", **link[code]} for code in CONTENT_LANGUAGES}}
                 for link in section.get("links", ())
             ]}
            for section in entry.get("sections", ())
        ]
    return entry


# --- entries that exist -------------------------------------------------------------


def _existing(entry, spec, actor) -> Outcome | None:
    """The stored entry if it is this one, ``None`` if there is none, otherwise
    a refusal that names what is in the way."""
    slugs = [entry[code]["slug"].strip() for code in CONTENT_LANGUAGES]
    address = Q(translations__slug__in=slugs) | Q(translations__public_slug__in=slugs)
    title = Q()
    for code in CONTENT_LANGUAGES:
        for name in ("slug", "public_slug"):
            address |= Q(**{f"live_i18n__{code}__{name}__in": slugs})
        title |= Q(translations__language_code=code, translations__title__iexact=" ".join(entry[code]["title"].split()))
    objects = spec.model._default_manager
    at_address = set(objects.filter(address).values_list("pk", flat=True))
    rows = objects.filter(Q(pk__in=at_address) | Q(pk__in=objects.filter(title).values("pk"))).order_by("pk")
    public = set(objects.visible_on_site().filter(pk__in=rows.values("pk")).values_list("pk", flat=True))
    matches, hidden = [], False
    for obj in rows:
        if actor.has_perm("content.manage", obj):
            if _is_stored(obj, entry, actor):
                return _outcome("exists", obj)
            matches.append(Match(best_title(obj)[0], obj.status, obj.pk, _editor_url(spec, obj)))
        elif obj.pk in public:
            matches.append(Match(_public_title(obj), "published", url=obj.get_absolute_url()))
        else:
            # A draft of somebody else. Its address is taken, which the editor
            # says as well; that its title is the same stays private.
            hidden = hidden or obj.pk in at_address
    if hidden:
        matches.append(Match(_("An entry of somebody else that is not online")))
    if matches:
        raise ImportRefused(
            "duplicate", _("There is already an entry with this title or web address. Nothing was saved."),
            matches=matches, status=409,
        )
    return None


def _public_title(obj) -> str:
    texts = obj.live_i18n or {}
    code = next((code for code in (translation.get_language(), *CONTENT_LANGUAGES) if code in texts), "")
    return texts[code].get("title", "") if code else best_title(obj)[0]


def _is_stored(obj, entry, actor) -> bool:
    """Would importing ``entry`` leave ``obj`` as it is? Tried out and undone:
    only the forms know how a text looks once it is stored."""
    aligned = _aligned(obj, entry)
    if aligned is None:
        return False
    with editing(obj, actor=actor, comment="", expected_token=None) as session:
        before = editorial_fingerprint(session.obj)
        same = not _write(session.obj, aligned) and editorial_fingerprint(session.obj) == before
        session.discard()
    return same


def _aligned(obj, entry) -> dict | None:
    """``entry`` with the numbers of the stored sections and links, position by
    position. ``None`` if they cannot be the same."""

    def numbered(wanted, stored):
        stored = list(stored.order_by("order", "pk"))
        if len(wanted) != len(stored) or any(part.get("id", row.pk) != row.pk for part, row in zip(wanted, stored, strict=True)):
            return None
        return [({**part, "id": row.pk}, row) for part, row in zip(wanted, stored, strict=True)]

    entry = {name: value for name, value in entry.items() if name != "remove_sections"}
    if "sections" not in entry:
        return entry
    if (pairs := numbered(entry["sections"], obj.sections)) is None:
        return None
    entry["sections"] = []
    for section, row in pairs:
        section.pop("remove_links", None)
        if "links" in section:
            if (links := numbered(section["links"], row.items)) is None:
                return None
            section["links"] = [link for link, _row in links]
        entry["sections"].append(section)
    return entry


# --- writing --------------------------------------------------------------------


@dataclass
class _Part:
    """A section or link: where it is stored and what the file says about it."""

    key: str
    obj: object = None
    wanted: dict = field(default_factory=dict)
    links: list[_Part] = field(default_factory=list)


def _write(obj, entry) -> list[Problem]:
    """Fill in the editor for each language and save. Returns what has to be
    corrected; the caller then discards what was written so far."""
    settings, problems = _settings(obj, entry)
    sections, wrong = _sections(obj, entry)
    problems += wrong
    stored = obj.get_available_languages() if obj.pk else ()
    problems += _untranslated(entry.get("sections", ()), {*stored, *(code for code in CONTENT_LANGUAGES if code in entry)}) if obj.pk else []
    if problems:
        return problems

    named = [code for code in CONTENT_LANGUAGES if code in entry or any(
        code in part.wanted for section in sections for part in (section, *section.links)
    )]
    languages = named or list(stored)[:1]
    # All languages first, so that one answer names everything there is to correct.
    editors = [_editor(obj, entry, settings, sections, code) for code in languages]
    for number, editor in enumerate(editors):
        if not editor.is_valid():
            problems += _problems(editor, with_settings=number == 0)
    if problems:
        return problems
    for number, code in enumerate(languages):
        # The first language created the sections the next one belongs to.
        editor = editors[0] if number == 0 else _editor(obj, entry, settings, sections, code)
        if not editor.is_valid():
            return _problems(editor)
        editor.save()
        for part, row in zip(sections, editor.sections, strict=True):
            part.key, part.obj = str(row.obj.pk), row.obj
            for link, item in zip(part.links, row.items, strict=True):
                link.key, link.obj = str(item.obj.pk), item.obj
    return []


def _editor(obj, entry, settings, sections, language) -> ContentEditor:
    data = QueryDict(mutable=True)
    data["form-complete"] = "1"
    for name, values in settings.items():
        data.setlist(f"settings-{name}", values)

    def write(prefix, stored, wanted, names):
        rows = stored._parler_meta.root_model.objects.filter(master_id=stored.pk, language_code=language) if stored and stored.pk else ()
        row = next(iter(rows), None)
        for name in names:
            data[f"{prefix}-{name}"] = wanted.get(language, {}).get(name, getattr(row, name, "") or "")

    write("text", obj, entry, EDITORS[obj._meta.concrete_model].text._meta.fields)
    for section in sections:
        prefix = f"section-{section.key}"
        data.appendlist("section", section.key)
        write(prefix, section.obj, section.wanted, ("title", "body"))
        for link in section.links:
            item = f"{prefix}-item-{link.key}"
            data.appendlist(f"{prefix}-item", link.key)
            write(item, link.obj, link.wanted, ("title", "teaser"))
            data[f"{item}-target"], data[f"{item}-url"] = ours, _other = _target(link)
            if language in link.wanted and ours and not data[f"{item}-title"].strip():
                data[f"{item}-title"] = _page_title(ours, language)
            if link.wanted.get("shown", link.obj.is_published if link.obj else True):
                data[f"{item}-is_published"] = "on"
    return ContentEditor(obj, language, data)


def _page_title(target: str, language: str) -> str:
    """What the editor takes as well if a link has no text of its own. Named
    here because a link the first language has just created is no longer new
    for the second, and would count as not translated."""
    kind, _sep, pk = target.partition(":")
    page = public_link_targets(kind, language).filter(pk=pk).first()
    return link_title(kind, page, language)[:200] if page else ""


def _target(link: _Part) -> tuple[str, str]:
    """``(page of ours, other address)`` as the form expects them."""
    if "to" not in link.wanted:
        item = link.obj
        if item is None:
            return "", ""
        return (f"{item.kind}:{item.object_id}" if item.object_id else ""), item.url
    to = link.wanted["to"].strip()
    if ours := _LINK.match(to):
        return f"{_LINK_KINDS[ours[1]]}:{ours[2]}", ""
    return "", to


def _settings(obj, entry) -> tuple[dict[str, list[str]], list[Problem]]:
    """The values of the settings form: what the file names, else what is stored."""
    names = EDITORS[obj._meta.concrete_model].settings._meta.fields
    values, problems = {}, []
    for name, model in (("categories", Category), ("tools", Tool)):
        if name not in names:
            continue
        stored = list(getattr(obj, name).values_list("pk", flat=True)) if obj.pk else []
        if name in entry:
            chosen, wrong = _chosen(model, name, entry[name])
            if "tags" in names:  # a prompt template
                wrong += [
                    Problem.at((name,), _("“%(tool)s” takes no prompts and cannot be assigned to a template.") % {"tool": tool})
                    for tool in Tool.objects.filter(pk__in=chosen, prompt_input="no").exclude(pk__in=stored)
                ]
            problems += wrong
        else:
            chosen = stored
        values[name] = [str(pk) for pk in chosen]
    if "tags" in names:
        tags = [" ".join(tag.split()) for tag in entry["tags"]] if "tags" in entry else list(obj.tags.names()) if obj.pk else []
        problems += [Problem.at(("tags",), _("A tag cannot be empty or contain quotation marks.")) for tag in tags if not tag or '"' in tag][:1]
        values["tags"] = [", ".join(f'"{tag}"' for tag in tags)]
    if "is_starter" in names and entry.get("starter", obj.is_starter):
        values["is_starter"] = ["on"]
    return values, problems


def _chosen(model, name, wanted) -> tuple[list[int], list[Problem]]:
    known, ids = defaultdict(set), set()
    for pk, text in model._parler_meta.root_model.objects.values_list("master_id", "name"):
        known[_key(text)].add(pk)
        ids.add(pk)
    chosen, problems = [], []
    for value in wanted:
        found = {value} & ids if isinstance(value, int) else known.get(_key(value), set())
        if len(found) == 1:
            chosen += found
        elif found:
            problems.append(Problem.at((name,), _("“%(name)s” exists more than once. Use the number instead: %(numbers)s.")
                                       % {"name": value, "numbers": ", ".join(map(str, sorted(found)))}))
        else:
            message = _("“%(name)s” is not in the Studio.") % {"name": value}
            if similar := difflib.get_close_matches(_key(value), known, n=3) if isinstance(value, str) else ():
                rows = model.objects.filter(pk__in=set().union(*(known[text] for text in similar)))
                message += " " + _("Similar: %(names)s.") % {"names": ", ".join(sorted(map(str, rows)))}
            problems.append(Problem.at((name,), message))
    return list(dict.fromkeys(chosen)), problems


def _key(text: str) -> str:
    return " ".join(text.split()).casefold()


def _new_tags(entry) -> list[str]:
    """Words that would become public tags by this import."""
    tags = {_key(tag): " ".join(tag.split()) for tag in entry.get("tags", ())}
    used = {name.casefold() for name in Tag.objects.values_list("name", flat=True)} if tags else set()
    return [tag for key, tag in tags.items() if key and key not in used]


def _sections(obj, entry) -> tuple[list[_Part], list[Problem]]:
    if not hasattr(type(obj), "sections"):
        return [], []
    stored = obj.sections.order_by("order", "pk") if obj.pk else ()
    parts, problems = _arranged(stored, entry.get("sections"), entry.get("remove_sections", ()), ("sections",), _("section"))
    for index, part in enumerate(parts):
        links = part.obj.items.order_by("order", "pk") if part.obj else ()
        part.links, wrong = _arranged(
            links, part.wanted.get("links"), part.wanted.get("remove_links", ()), ("sections", index, "links"), _("link"),
        )
        problems += wrong
    return parts, problems


def _arranged(stored, wanted, removed, path, noun) -> tuple[list[_Part], list[Problem]]:
    """Stored parts in the order of the file. Leaving one out is a mistake, not
    a request to delete it."""
    stored = {row.pk: row for row in stored}
    problems = [
        Problem.at(path, _("There is no %(noun)s with the number %(number)s in this entry.") % {"noun": noun, "number": pk})
        for pk in removed if pk not in stored
    ]
    left = {pk: row for pk, row in stored.items() if pk not in removed}
    if wanted is None:
        return [_Part(str(pk), row) for pk, row in left.items()], problems
    parts = []
    for index, part in enumerate(wanted):
        if "id" not in part:
            parts.append(_Part(f"new-{index + 1}", wanted=part))
        elif (row := left.pop(part["id"], None)) is not None:
            parts.append(_Part(str(row.pk), row, part))
        else:
            problems.append(Problem.at((*path, index, "id"), _("There is no %(noun)s with the number %(number)s in this entry, or it is named twice.")
                                       % {"noun": noun, "number": part["id"]}))
    problems += [
        Problem.at(path, _("The stored %(noun)s %(number)s (“%(title)s”) is not in the file. List it, or name it as one to remove.")
                   % {"noun": noun, "number": pk, "title": _any_title(row)})
        for pk, row in left.items()
    ]
    return parts, problems


def _any_title(row) -> str:
    return row.translations.order_by("language_code").values_list("title", flat=True).first() or ""


def _problems(editor: ContentEditor, *, with_settings: bool = True) -> list[Problem]:
    names = {setting: name for name, setting in _SETTINGS.items()}
    found = []

    def collect(form, **place):
        for name, errors in form.errors.items():
            label = form.fields[name].label if name in form.fields else ""
            shown = {"target": "to", "url": "to", "is_published": "shown", "__all__": ""}.get(name, names.get(name, name))
            if shown == "to":
                label = _("Target")
            found.extend(Problem(str(error), field=shown, label=label, **place) for error in errors)

    if with_settings:
        collect(editor.settings)
    collect(editor.text, language=editor.language)
    for number, section in enumerate(editor.sections, start=1):
        collect(section.form, language=editor.language, section=number)
        for link, item in enumerate(section.items, start=1):
            collect(item.form, language=editor.language, section=number, link=link)
    return found


# --- answering ------------------------------------------------------------------


def _fresh(obj):
    return type(obj)._default_manager.get(pk=obj.pk)


def _editor_url(spec, obj) -> str:
    return reverse("studio:content_edit", args=(spec.key, obj.pk))


def _outcome(result: str, obj, **facts) -> Outcome:
    spec = content_type_for(obj)
    return Outcome(
        result=result, type=_TYPE_OF[spec.key], title=best_title(obj)[0], status=obj.status, author=person(obj.author),
        id=obj.pk, token=content_token(obj), planned=planned_date(obj) if obj.publish_at else "",
        addresses={code: f"{_editor_url(spec, obj)}?content={code}" for code in CONTENT_LANGUAGES}, **facts,
    )


def _checked(before, obj, actor, mode) -> dict:
    """What only a check tells: the differences, and whether it could be submitted."""
    if mode != Mode.CHECK:
        return {}
    after = build_editorial_payload(obj)
    comparisons = [
        (code, compare(build_document(before, code) if before and code in languages_of(before) else [], build_document(after, code)))
        for code in languages_of(after)
    ]
    reason = ""
    if obj.status != "review":
        try:
            _submit(obj, actor)
        except ImportRefused as refused:
            reason = " ".join([refused.message, *(f"{problem.place}: {problem.message}" for problem in refused.problems)])
    return {"comparisons": comparisons, "not_submittable": reason}


# --- handing out ------------------------------------------------------------------


def export_entry(obj) -> dict:
    """``obj`` in the format of the import, with the token a change needs.
    Importing it again changes nothing."""
    model = obj._meta.concrete_model
    editor = EDITORS[model]
    entry = {"format": FORMAT, "version": VERSION, "type": _TYPE_OF[content_type_for(obj).key], "id": obj.pk, "token": content_token(obj)}
    for name, related in (("categories", Category), ("tools", Tool)):
        if name in editor.settings._meta.fields:
            entry[name] = _names(related, getattr(obj, name).order_by("pk"))
    if "tags" in editor.settings._meta.fields:
        entry["tags"] = sorted(obj.tags.names())
    if "is_starter" in editor.settings._meta.fields:
        entry["starter"] = obj.is_starter
    entry |= _texts(obj, editor.text._meta.fields)
    if hasattr(model, "sections"):
        entry["sections"] = [
            {"id": section.pk, **_texts(section, ("title", "body")), "links": [
                {"id": item.pk, "to": _link_of(item), "shown": item.is_published, **_texts(item, ("title", "teaser"))}
                for item in section.items.order_by("order", "pk")
            ]}
            for section in obj.sections.order_by("order", "pk")
        ]
    return entry


def _names(model, rows) -> list:
    """German names where they are unmistakable, else numbers."""
    texts = model._parler_meta.root_model.objects
    result = []
    for row in rows:
        name = texts.filter(master_id=row.pk).order_by("language_code").values_list("name", flat=True).first() or ""
        found, _wrong = _chosen(model, "", [name])
        result.append(name if found == [row.pk] else row.pk)
    return result


def _texts(obj, names) -> dict:
    rows = obj.translations.order_by("language_code")
    return {row.language_code: {name: getattr(row, name) or "" for name in names} for row in rows if row.language_code in CONTENT_LANGUAGES}


def _link_of(item) -> str:
    if not item.object_id:
        return item.url
    kinds = {kind: name for name, kind in _LINK_KINDS.items()}
    return f"{kinds[item.kind]}:{item.object_id}"
