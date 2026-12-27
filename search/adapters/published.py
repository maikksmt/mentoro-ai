"""
Published text around an editorial object, as database expressions.

A guide's sections, a comparison's entries and the names of linked tools make
up most of what a visitor reads, but they do not live in ``live_i18n``. Each
expression here follows the rule of the public page it belongs to:

* the snapshot written on publishing (``live_structure``, ``live_entries``) is
  the only source once it exists;
* content published before that snapshot existed shows its current rows, so
  those are searched - see :mod:`core.live_structure`;
* one language only, never another one as a substitute;
* a tool counts only while it is public itself.

Written as SQL because the snapshots have to be taken apart and compared with
the tools inside the database: this way everything stays part of the adapter's
one query, and nothing is loaded per result. The statements are constants;
every value is passed as a parameter. Each yields a JSON array of texts.
"""
from __future__ import annotations

from collections.abc import Iterator

from django.db.models import JSONField, Model
from django.db.models.expressions import RawSQL
from django.utils import timezone

from guides.models import Guide
from prompts.models import Prompt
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

_COMPARISON_ENTRIES = """
    CASE WHEN jsonb_typeof(compare_comparison.live_entries) = 'array' THEN (
        SELECT jsonb_agg(entry.value -> 'translations' -> %s ORDER BY entry.ordinality)
        FROM jsonb_array_elements(compare_comparison.live_entries)
            WITH ORDINALITY AS entry
        JOIN catalog_tool AS tool ON to_jsonb(tool.id) = entry.value -> 'tool_id'
        WHERE tool.published_at <= %s
    ) WHEN compare_comparison.live_entries IS NULL THEN (
        SELECT jsonb_agg(
            jsonb_build_array(text.label, text.summary, text.pros, text.cons, text.special)
            ORDER BY entry.position, entry.id
        )
        FROM compare_comparisontoolentry AS entry
        JOIN compare_comparisontoolentry_translation AS text ON text.master_id = entry.id
        JOIN catalog_tool AS tool ON tool.id = entry.tool_id
        WHERE entry.comparison_id = compare_comparison.id
            AND text.language_code = %s AND tool.published_at <= %s
    ) END
"""

_COMPARISON_TOOLS = """(
    SELECT jsonb_agg(name.name ORDER BY name.name)
    FROM catalog_tool_translation AS name
    JOIN catalog_tool AS tool ON tool.id = name.master_id
    WHERE name.language_code = %s AND tool.published_at <= %s AND CASE
        WHEN compare_comparison.live_entries IS NOT NULL
        THEN compare_comparison.live_entries
            @> jsonb_build_array(jsonb_build_object('tool_id', tool.id))
        ELSE EXISTS (
            SELECT 1 FROM compare_comparisontoolentry AS entry
            WHERE entry.comparison_id = compare_comparison.id AND entry.tool_id = tool.id
        ) END
)"""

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

_GUIDE_CATEGORIES = """(
    SELECT jsonb_agg(name.name ORDER BY name.name)
    FROM catalog_category_translation AS name
    WHERE name.language_code = %s AND CASE
        WHEN guides_guide.live_structure ? 'categories'
        THEN guides_guide.live_structure -> 'categories' @> to_jsonb(name.master_id)
        ELSE EXISTS (
            SELECT 1 FROM guides_guide_categories AS link
            WHERE link.guide_id = guides_guide.id AND link.category_id = name.master_id
        ) END
)"""

# The same statement for the three types that link tools directly.
_LINKED_TOOLS = """(
    SELECT jsonb_agg(name.name ORDER BY name.name)
    FROM catalog_tool_translation AS name
    JOIN catalog_tool AS tool ON tool.id = name.master_id
    WHERE name.language_code = %s AND tool.published_at <= %s AND CASE
        WHEN {table}.live_structure ? 'tools'
        THEN {table}.live_structure -> 'tools' @> to_jsonb(tool.id)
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


def comparison_entries(language_code: str) -> RawSQL:
    """What a comparison says about each tool."""
    now = timezone.now()
    return _texts(_COMPARISON_ENTRIES, language_code, now, language_code, now)


def comparison_tools(language_code: str) -> RawSQL:
    return _texts(_COMPARISON_TOOLS, language_code, timezone.now())


def prompt_tags(language_code: str) -> RawSQL:
    """Tags have no translation: one list for all languages."""
    return _texts(_PROMPT_TAGS)


def linked_tools(model: type[Model]):
    """The names of the tools a guide, prompt or use case is about."""

    def source(language_code: str) -> RawSQL:
        return _texts(_LINKED_TOOLS_BY_MODEL[model], language_code, timezone.now())

    return source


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
