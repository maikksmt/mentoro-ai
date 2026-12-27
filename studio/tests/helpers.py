"""Shared by all Studio tests: people, content of every type, and forms that
are filled in the way a browser would - read from the real page, changed,
sent back. That way a test notices when page and form handling drift apart."""
from __future__ import annotations

import itertools
from unittest import mock

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import Client
from django.urls import reverse
from django.utils import translation
from lxml import html

from catalog.models import Tool
from compare.models import Comparison, ComparisonToolEntry
from core.editorial_content import creating
from core.editorial_workflow import perform, workflow_token
from guides.models import Guide, GuideItem, GuideSection
from prompts.models import Prompt
from usecases.models import UseCase

SUBMIT, APPROVE, REWORK = "submit_for_review", "approve", "request_rework"
PUBLISH, ARCHIVE, RESTORE = "publish", "archive", "restore_to_draft"

#: The content types the Studio offers
MODELS = {"guides": Guide, "prompts": Prompt, "usecases": UseCase}
_counter = itertools.count(1)


def make_user(name, *groups, **extra):
    user = get_user_model().objects.create_user(name, f"{name}@example.test", "pw", **extra)
    for group in groups:
        user.groups.add(Group.objects.get_or_create(name=group)[0])
    return user


def make_people(cls):
    """Every role from the contract as class attributes."""
    # A request to /de/ leaves German active for whatever runs next.
    translation.activate("en")
    cls.author = make_user("author", "Author", first_name="Ada", last_name="Author")
    cls.other_author = make_user("other", "Author")
    cls.editor = make_user("editor", "Editor", first_name="Eda", last_name="Editor")
    cls.admin = make_user("admin", "Admin")
    cls.superuser = make_user("root", is_superuser=True, is_staff=True)
    cls.plain = make_user("plain")
    cls.staff = make_user("staff", is_staff=True)


def make_tool(name=None):
    number = next(_counter)
    tool = Tool.objects.create(slug=f"tool-{number}")
    for language in ("en", "de"):
        tool.create_translation(language, name=name or f"Tool {number}", short_description="Short.")
    return Tool.objects.get(pk=tool.pk)


def add_text(obj, language, **values):
    obj._parler_meta.root_model.objects.create(master=obj, language_code=language, **values)
    obj._translations_cache.clear()


def make_content(key, author, *, title="First title", languages=("en",), children=True, tools=()):
    """A draft like the Studio saves it, nested rows and first revision included."""
    with creating(MODELS[key], actor=author) as session:
        obj = session.obj
        obj.save()
        for language in languages:
            text = {"title": f"{title} {language}", "slug": f"{key}-{next(_counter)}-{language}",
                    "intro": f"<p>Intro {language}</p>", "body": f"<p>Body {language}</p>"}
            if key == "usecases":
                text["persona"] = f"Persona {language}"
            add_text(obj, language, **text)
        if tools:
            obj.tools.set(tools)
        if children and key == "guides":
            for number in (1, 2):
                section = GuideSection.objects.create(guide=obj, order=number)
                item = GuideItem.objects.create(section=section, kind="external", url="https://example.com/", order=1)
                for language in languages:
                    add_text(section, language, title=f"Section {number} {language}", body="<p>Text</p>")
                    add_text(item, language, title=f"Link {number} {language}", teaser="")
    return fresh(obj)


def make_stored_comparison(author, *, title="First title", languages=("en",), tools=(), published_by=None):
    """
    A comparison from the time they could still be written: the rows, texts and
    versions that are in the database today. Published if ``published_by`` (an
    editor) is given.
    """
    with mock.patch("core.retired.RETIRED_MODELS", frozenset()):
        with creating(Comparison, actor=author) as session:
            obj = session.obj
            obj.save()
            for language in languages:
                add_text(obj, language, title=f"{title} {language}", slug=f"comparisons-{next(_counter)}-{language}",
                         intro=f"<p>Intro {language}</p>", body=f"<p>Body {language}</p>")
            for number, tool in enumerate(tools or (make_tool(), make_tool())):
                entry = ComparisonToolEntry.objects.create(comparison=obj, tool=tool, position=number)
                for language in languages:
                    add_text(entry, language, label=f"Label {number} {language}", summary="<p>Sum</p>")
        if published_by:
            return act(obj, (SUBMIT, author), (APPROVE, published_by), (PUBLISH, author))
    return fresh(obj)


def fresh(obj):
    """``status`` is protected, so ``refresh_from_db()`` is not an option."""
    return type(obj)._default_manager.get(pk=obj.pk)


def act(obj, *steps):
    """Run ``(action, person[, note])`` steps through the workflow service."""
    for action, person, *note in steps:
        obj = perform(fresh(obj), action, actor=person, token=workflow_token(fresh(obj)), note="".join(note))
    return obj


def make_submitted(key, author, **kwargs):
    return act(make_content(key, author, **kwargs), (SUBMIT, author))


def make_published(key, author, reviewer, **kwargs):
    return act(make_submitted(key, author, **kwargs), (APPROVE, reviewer), (PUBLISH, author))


def text_of(obj, language="en"):
    return obj.translations.get(language_code=language)


def public_url(obj, language="en"):
    """The address visitors use for this language version."""
    with translation.override(language):
        return obj.get_absolute_url(language=language)


def url_for(name, obj, *args):
    key = next(key for key, model in MODELS.items() if isinstance(obj, model))
    return reverse(f"studio:{name}", args=(key, obj.pk, *args))


def signed_in(user) -> Client:
    client = Client()
    client.force_login(user)
    return client


def form_data(response, form_id="editor-form") -> dict:
    """What a browser would submit for the form as shown. Lists keep document
    order, on which nested rows depend."""
    page = html.fromstring(response.content.decode())
    (form,) = page.xpath(f"//form[@id='{form_id}']")
    data: dict[str, list[str]] = {}
    for control in form.xpath(".//input[@name] | .//select[@name] | .//textarea[@name]"):
        if control.get("disabled") is not None or control.xpath("ancestor::template"):
            continue
        name, kind = control.get("name"), control.get("type", "")
        if control.tag == "select":
            values = [option.get("value", "") for option in control.xpath(".//option[@selected]")]
            values = values or [option.get("value", "") for option in control.xpath("(.//option)[1]")]
        elif control.tag == "textarea":
            values = [(control.text or "").removeprefix("\n")]
        elif kind in {"checkbox", "radio"}:
            values = [control.get("value", "on")] if control.get("checked") is not None else []
        elif kind in {"submit", "button", "file"}:
            continue
        else:
            values = [control.get("value", "")]
        if values:
            data.setdefault(name, []).extend(values)
    return data




def edit(client, obj, language="en", follow=False, **changes):
    """Open the editor, change root text fields, save."""
    url = f"{url_for('content_edit', obj)}?content={language}"
    data = form_data(client.get(url))
    for name, value in changes.items():
        data[f"text-{name}"] = value
    return client.post(url, data, follow=follow)


def press(client, obj, action, **data):
    """A workflow button in the editor, with the token the page contains."""
    page = client.get(url_for("content_edit", obj))
    return client.post(
        url_for("content_action", obj, action), {**form_data(page, "workflow-form"), **data}
    )


def decide(client, obj, decision, note=""):
    """Approve or send back on the review page."""
    page = client.get(url_for("review", obj))
    return client.post(url_for("review", obj), {**form_data(page, "decision"), "decision": decision, "note": note})
