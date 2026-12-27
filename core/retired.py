"""
Content types that MentoroAI no longer offers.

Their rows, versions and published snapshots stay in the database, but nobody
creates, edits or publishes them any more. The write services
(:mod:`core.editorial_content`, :mod:`core.editorial_workflow`,
:mod:`core.editorial_revisions`) ask here, so no calling surface can forget it.
See ``docs/COMPARISONS_RETIREMENT.md``.
"""
from __future__ import annotations

from django.core.exceptions import PermissionDenied

#: ``app_label.model_name``
RETIRED_MODELS = frozenset({"compare.comparison"})


def is_retired(obj_or_model) -> bool:
    return obj_or_model._meta.concrete_model._meta.label_lower in RETIRED_MODELS


def refuse_retired(obj_or_model) -> None:
    """Holds for every role: this is a product decision, not a permission."""
    if is_retired(obj_or_model):
        raise PermissionDenied("this content type is retired")
