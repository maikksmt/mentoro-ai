"""
Published text around an editorial object, as database expressions.

A guide's sections and the names of linked tools make up most of what a visitor reads, but they do not live in ``live_i18n``. Each
expression here follows the rule of the public page it belongs to:

* the snapshot written on publishing (``live_structure``) is
  the only source once it exists;
* content published before that snapshot existed shows its current rows, so
  those are searched - see :mod:`core.live_structure`;
* one language only, never another one as a substitute;
* a tool counts only while it is public itself.

Written as SQL because the snapshots have to be taken apart and compared with
the tools inside the database: this way everything stays part of the adapter's
two queries, and nothing is loaded per result. The statements are constants;
every value is passed as a parameter. Each yields a JSON array of texts.
"""
from __future__ import annotations

from collections.abc import Iterator

from django.db.models import JSONField, Model
from django.db.models.expressions import RawSQL
from django.utils import timezone

from guides.models import Guide
from prompts.models import Prompt
from search.result_types import SearchFacet, SearchTopic
from usecases.models import UseCase

_GUIDE_SECTIONS = """
    CASE WHEN guides_guide.live_structure ? 'sections' THEN (
        SELECT jsonb_agg(section.value -> 'i18n' -> %s ORDER BY section.ordinality)
        FROM jsonb_array_elements(guides_guide.live_structure -> 'sections')
            WITH ORDINALITY AS section
    ) ELSE (
        SELECT jsonb_agg(
            CASE WHEN section.live_i18n = '{}'::jsonb
            THEN jsonb_build_object('title', text.title, 'body', text.body)
            ELSE section.live_i18n -> %s END
            ORDER BY section."order", section.id
        )
        FROM guides_guidesection AS section
        LEFT JOIN guides_guidesection_translation AS text
            ON text.master_id = section.id AND text.language_code = %s
        WHERE section.guide_id = guides_guide.id
    ) END
"""

_PROMPT_TAGS = """
    CASE WHEN prompts_prompt.live_structure ? 'tags'
    THEN prompts_prompt.live_structure -> 'tags' ELSE (
        SELECT jsonb_agg(tag.name ORDER BY tag.name)
        FROM taggit_taggeditem AS tagged
        JOIN taggit_tag AS tag ON tag.id = tagged.tag_id
        JOIN django_content_type AS type ON type.id = tagged.content_type_id
        WHERE type.app_label = 'prompts' AND type.model = 'prompt'
            AND tagged.object_id = prompts_prompt.id
    ) END
"""

# ``published`` takes the list out of the snapshot once. A snapshot is large and
# stored compressed: read inside the condition, it would be unpacked again for
# every category or tool there is, which took most of the time of a search.
# OFFSET 0 keeps PostgreSQL from moving it back there. ``ids`` is NULL exactly
# when the snapshot has no such list.
_CATEGORIES = """(
    SELECT jsonb_agg({value} ORDER BY name.name)
    FROM (SELECT {table}.live_structure -> 'categories' AS ids OFFSET 0) AS published
    CROSS JOIN catalog_category_translation AS name
    WHERE name.language_code = %s AND CASE
        WHEN published.ids IS NOT NULL THEN published.ids @> to_jsonb(name.master_id)
        ELSE EXISTS (
            SELECT 1 FROM {table}_categories AS link
            WHERE link.{own}_id = {table}.id AND link.category_id = name.master_id
        ) END
)"""

_GUIDE_CATEGORIES = _CATEGORIES.format(value="name.name", table="guides_guide", own="guide")

_CATEGORY_TOPIC = "jsonb_build_object('key', name.slug, 'name', name.name)"
_CATEGORY_TOPICS_BY_MODEL: dict[type[Model], str] = {
    Guide: _CATEGORIES.format(value=_CATEGORY_TOPIC, table="guides_guide", own="guide"),
    UseCase: _CATEGORIES.format(value=_CATEGORY_TOPIC, table="usecases_usecase", own="usecase"),
}

# The same statement for the three types that link tools directly.
_LINKED_TOOLS = """(
    SELECT jsonb_agg(name.name ORDER BY name.name)
    FROM (SELECT {table}.live_structure -> 'tools' AS ids OFFSET 0) AS published
    CROSS JOIN catalog_tool_translation AS name
    JOIN catalog_tool AS tool ON tool.id = name.master_id
    WHERE name.language_code = %s AND tool.published_at <= %s AND CASE
        WHEN published.ids IS NOT NULL THEN published.ids @> to_jsonb(tool.id)
        ELSE EXISTS (
            SELECT 1 FROM {table}_tools AS link
            WHERE link.{own}_id = {table}.id AND link.tool_id = tool.id
        ) END
)"""

_LINKED_TOOLS_BY_MODEL: dict[type[Model], str] = {
    Guide: _LINKED_TOOLS.format(table="guides_guide", own="guide"),
    Prompt: _LINKED_TOOLS.format(table="prompts_prompt", own="prompt"),
    UseCase: _LINKED_TOOLS.format(table="usecases_usecase", own="usecase"),
}


def _texts(sql: str, *params) -> RawSQL:
    return RawSQL(sql, params, output_field=JSONField())  # nosec B611  # constant SQL, values as parameters


def guide_sections(language_code: str) -> RawSQL:
    """Titles and texts of the sections."""
    return _texts(_GUIDE_SECTIONS, language_code, language_code, language_code)


def guide_categories(language_code: str) -> RawSQL:
    return _texts(_GUIDE_CATEGORIES, language_code)


def category_topics(model: type[Model]):
    """Address and name of each published category, for the filter by topic."""

    def source(language_code: str) -> RawSQL:
        return _texts(_CATEGORY_TOPICS_BY_MODEL[model], language_code)

    return source


def prompt_tags(language_code: str) -> RawSQL:
    """Tags have no translation: one list for all languages."""
    return _texts(_PROMPT_TAGS)


def linked_tools(model: type[Model]):
    """The names of the tools a guide, prompt or use case is about."""

    def source(language_code: str) -> RawSQL:
        return _texts(_LINKED_TOOLS_BY_MODEL[model], language_code, timezone.now())

    return source


def topics_in(value, facet: SearchFacet) -> tuple[SearchTopic, ...]:
    """The topics in the value of :func:`category_topics` or :func:`prompt_tags`."""
    pairs = ((item["key"], item["name"]) if isinstance(item, dict) else (item.casefold(), item) for item in value or ())
    return tuple(dict.fromkeys(SearchTopic(facet, key, name) for key, name in pairs))


def texts_in(value) -> str:
    """
    All texts inside such a value, in order, as the source of an excerpt.

    A paragraph each, so that the last word of one and the first of the next
    do not become one.
    """

    def walk(node) -> Iterator[str]:
        if isinstance(node, str):
            yield node
        elif isinstance(node, dict):
            for child in (node.get("title"), *(v for k, v in node.items() if k != "title")):
                yield from walk(child)
        elif isinstance(node, list):
            for child in node:
                yield from walk(child)

    return "".join(f"<p>{text}</p>" for text in walk(value) if text)
