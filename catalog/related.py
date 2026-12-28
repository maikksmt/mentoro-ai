"""
Which tools are close to another one.

Tools share categories, and nearly all of them share the broad ones. A shared
category therefore counts the more the fewer tools it has: "Voice and audio"
says a lot, "Productivity" next to nothing.
"""
from __future__ import annotations

import math
from collections import Counter

from .models import Tool

#: Below this two tools have hardly more than a broad category in common.
MIN_SIMILARITY = 0.3


def similar_tools(tool: Tool, language_code: str, limit: int = 3) -> list[Tool]:
    """Public tools for a similar job, the closest first."""
    public = Tool.objects.public()
    categories: dict[int, set[int]] = {}
    rows = Tool.categories.through.objects.filter(tool__in=public.order_by().values("pk"))
    for pk, category in rows.values_list("tool_id", "category_id"):
        categories.setdefault(pk, set()).add(category)
    own = categories.pop(tool.pk, set())
    if not own:
        return []

    uses = Counter(category for assigned in (own, *categories.values()) for category in assigned)
    total = len(categories) + 2  # never 0, even if every tool is in the category
    weight = {category: math.log(total / count) ** 2 for category, count in uses.items()}

    def length(assigned: set[int]) -> float:
        return math.sqrt(sum(weight[category] for category in assigned))

    ranked = []
    for pk, assigned in categories.items():
        shared = own & assigned
        if shared:
            similarity = sum(weight[category] for category in shared) / (length(own) * length(assigned))
            if similarity >= MIN_SIMILARITY:
                ranked.append((-similarity, pk))
    chosen = [pk for _similarity, pk in sorted(ranked)[:limit]]
    found = public.language(language_code).prefetch_related("translations").in_bulk(chosen)
    return [found[pk] for pk in chosen if pk in found]
