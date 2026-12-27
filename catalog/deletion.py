"""Guard against deleting a tool that comparisons still need."""
from __future__ import annotations


def comparisons_using(tool) -> list:
    """
    The comparisons whose entries refer to ``tool``.

    ``ComparisonToolEntry.tool`` cascades, and an entry is not a mere link: it
    carries translated texts about the tool. Deleting the tool would silently
    destroy them, so callers refuse while this list is not empty.
    """
    entries = tool.comparison_entries.select_related("comparison").order_by("comparison_id")
    return [entry.comparison for entry in entries]
