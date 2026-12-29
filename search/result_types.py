"""
The result contract shared by every search adapter, the search service and
the result template.

Pure data: no model instances, no querysets, no lazy translations, no
HTML-safe strings.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum


class SearchResultKind(StrEnum):
    """
    The globally searchable content types.

    Values match the kind strings already used across the project
    (``to_teaser_item``, ``GuideItem.kind``, the ``btn-*`` card classes), so
    templates, CSS intents and logs need no translation table.
    """

    TOOL = "tool"
    GUIDE = "guide"
    PROMPT = "prompt"
    USE_CASE = "usecase"


class SearchMatchedField(StrEnum):
    """
    Which kind of field produced the match.

    ``METADATA`` covers what describes the result itself without being its
    running text - category, tag, persona, vendor - so app-specific field names
    stay out of this shared contract. ``RELATED`` is the name of something it
    links to: a guide that uses ChatGPT is a weaker answer to "chatgpt" than
    one that writes about it.
    """

    TITLE = "title"
    SUMMARY = "summary"
    BODY = "body"
    METADATA = "metadata"
    RELATED = "related"


class SearchFacet(StrEnum):
    """
    What sorts the content of one kind by subject.

    Tools, guides and practical examples share the categories, prompt templates
    have tags; both stay what they are (docs/INFORMATION_ARCHITECTURE.md).
    """

    CATEGORY = "category"
    TAG = "tag"


@dataclass(frozen=True, slots=True)
class SearchTopic:
    """
    One published category or tag of a result.

    ``key`` identifies it within its facet: the public address of a category in
    the language of the search, or the folded name of a tag. The name is only
    for display, so two spellings of one tag are the same topic.
    """

    facet: SearchFacet
    key: str
    name: str = field(compare=False)

    @property
    def value(self) -> str:
        """How the topic is written in an address."""
        return f"{self.facet}-{self.key}"


@dataclass(frozen=True, slots=True)
class SearchResult:
    """
    One search hit, ready for ranking and template rendering.

    ``summary`` is plain text, ``url`` is an internal public detail URL (never
    an external tool website), and ``rank`` is the database relevance score
    exactly as returned - adapters must not rescale it against their own
    maximum, which would lift a weak hit from a small content type above a
    strong hit from a large one.
    """

    kind: SearchResultKind
    object_id: int
    title: str
    summary: str
    url: str
    language_code: str
    published_at: datetime | None
    updated_at: datetime | None
    rank: float
    matched_field: SearchMatchedField
    #: What the published version is assigned to, in the language of the search.
    topics: tuple[SearchTopic, ...] = ()

    def __post_init__(self) -> None:
        if self.object_id <= 0:
            raise ValueError(f"object_id must be positive, got {self.object_id!r}")
        if not self.title.strip():
            raise ValueError("title must not be empty")
        if not self.url.strip():
            raise ValueError("url must not be empty")
        if not self.language_code.strip():
            raise ValueError("language_code must not be empty")
        if not math.isfinite(self.rank):
            raise ValueError(f"rank must be a finite number, got {self.rank!r}")
        if self.rank < 0:
            raise ValueError(f"rank must not be negative, got {self.rank!r}")
