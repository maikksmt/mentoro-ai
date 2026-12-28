"""The topics above the lists of guides and practical examples."""
from __future__ import annotations

from django.db.models import QuerySet

from core.live_structure import live_relation_sets

from .models import Category


class CategoryFilterMixin:
    """
    For a ``ListView`` of editorial pages: ``?category=<address>`` shows the
    pages of one category, going by what is published.

    Only categories with pages are offered, and only if there is something to
    choose. An address works in every language, so switching the language
    keeps the choice.
    """

    #: One topic alone is no choice.
    MIN_TOPICS = 2

    def in_category(self, visible: QuerySet, language_code: str) -> QuerySet:
        assigned = live_relation_sets(visible, "categories")
        used = set().union(*assigned.values())
        topics = list(
            Category.objects.translated(language_code).filter(pk__in=used)
            .prefetch_related("translations").order_by("translations__name", "pk")
        ) if used else []
        self.topics = topics if len(topics) >= self.MIN_TOPICS else []
        self.topic = None
        slug = self.request.GET.get("category")
        if not slug:
            return visible
        self.topic = Category.objects.filter(translations__slug=slug, pk__in=used).distinct().first()
        if self.topic is None:
            return visible.none()
        return visible.filter(pk__in=[pk for pk, categories in assigned.items() if self.topic.pk in categories])

    def topic_context(self) -> dict:
        return {"topics": self.topics, "topic": self.topic, "category": self.request.GET.get("category", "")}
