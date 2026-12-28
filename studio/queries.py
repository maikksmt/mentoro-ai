"""Content lists, the review queue and the counters derived from them."""
from __future__ import annotations

from dataclasses import dataclass, field

from django.contrib.contenttypes.models import ContentType as DjangoContentType
from django.core.paginator import Paginator
from django.db.models import (
    CharField,
    Exists,
    F,
    IntegerField,
    OuterRef,
    Q,
    Subquery,
    Value,
)
from django.db.models.functions import Coalesce, Lower
from django.utils.translation import get_language

from core.authz import EditorialActor
from core.editorial_notifications import unread_notifications
from studio.content_types import CONTENT_TYPES, ContentType
from studio.state import CONTENT_LANGUAGES, best_title, language_states, public_ids

PAGE_SIZE = 20
STATUSES = ("draft", "review", "rework", "approved", "published", "archived")
SORTS = {
    "updated": ("-sort_updated", "-pk"),
    "oldest": ("sort_updated", "pk"),
    "title": ("sort_title", "-sort_updated"),
    "published": (F("sort_published").desc(nulls_last=True), "-pk"),
}


@dataclass
class ContentRow:
    spec: ContentType
    obj: object
    title: str
    title_language: str
    is_public: bool
    languages: list

    @property
    def title_is_foreign(self) -> bool:
        """Shown in another language because there is none in this one."""
        return bool(self.title_language) and self.title_language != get_language()

    @property
    def has_unpublished_changes(self) -> bool:
        return self.is_public and self.obj.status != "published"

    @property
    def edit_language(self) -> str:
        return self.title_language or get_language()


@dataclass
class ContentFilter:
    """The validated state of a list's filter bar; unknown values are ignored."""

    type_key: str = ""
    status: str = ""
    q: str = ""
    language: str = ""
    online: str = ""
    author: str = ""
    sort: str = "updated"
    scope: str = "mine"
    #: everything needed to rebuild the query string
    params: dict = field(default_factory=dict)

    @classmethod
    def from_request(cls, data, actor: EditorialActor, *, type_key: str = "") -> ContentFilter:
        def pick(name, allowed, default=""):
            value = data.get(name, default)
            return value if value in allowed else default

        result = cls(
            type_key=type_key or pick("type", [spec.key for spec in CONTENT_TYPES]),
            status=pick("status", STATUSES),
            q=data.get("q", "").replace("\x00", "").strip()[:100],
            language=pick("language", [f"no-{code}" for code in CONTENT_LANGUAGES]),
            online=pick("online", ("yes", "changes", "no", "planned")),
            sort=pick("sort", SORTS, "updated"),
            # Only admins have anything but their own content to look at.
            scope=pick("scope", ("mine", "all"), "mine") if actor.is_admin else "mine",
        )
        if actor.is_admin and data.get("author", "").isascii() and data.get("author", "").isdigit():
            result.author = data["author"][:9]
        result.params = {
            name: value
            for name, value in (
                ("type", "" if type_key else result.type_key),
                ("status", result.status),
                ("q", result.q),
                ("language", result.language),
                ("online", result.online),
                ("author", result.author),
                ("sort", "" if result.sort == "updated" else result.sort),
                ("scope", "" if result.scope == "mine" else result.scope),
            )
            if value
        }
        return result

    @property
    def is_narrowed(self) -> bool:
        return any((self.status, self.q, self.language, self.online, self.author))


def manageable(actor: EditorialActor, model, *, only_own: bool = True):
    """Rows for "my content". For everybody but admins that is their own."""
    queryset = model._default_manager.order_by()
    if only_own or not actor.is_admin:
        queryset = queryset.filter(author=actor.user)
    return queryset


def _filtered(actor: EditorialActor, spec: ContentType, filters: ContentFilter):
    model = spec.model
    queryset = manageable(actor, model, only_own=filters.scope == "mine" and not filters.author)
    translations = model._parler_meta.root_model.objects.filter(master=OuterRef("pk"))
    if filters.status:
        queryset = queryset.filter(status=filters.status)
    elif filters.online != "yes":
        # Archived content is out of the way unless asked for.
        queryset = queryset.exclude(status="archived")
    if filters.author:
        queryset = queryset.filter(author_id=int(filters.author))
    if filters.q:
        text = Q(title__icontains=filters.q) | Q(intro__icontains=filters.q)
        queryset = queryset.filter(Exists(translations.filter(text)))
    if filters.language:
        code = filters.language.removeprefix("no-")
        queryset = queryset.exclude(Exists(translations.filter(language_code=code)))
    if filters.online:
        online = model._default_manager.visible_on_site().order_by().values("pk")
        if filters.online == "planned":
            queryset = queryset.filter(publish_at__isnull=False)
        elif filters.online == "no":
            queryset = queryset.exclude(pk__in=online)
        else:
            queryset = queryset.filter(pk__in=online)
            if filters.online == "changes":
                queryset = queryset.exclude(status="published")
    return queryset


def content_page(actor: EditorialActor, filters: ContentFilter, page_number):
    """One page across all requested types; ``page.rows`` holds the rows.

    The database merges, sorts and cuts; only the objects of this page are
    loaded, with one query per type.
    """
    specs = [spec for spec in CONTENT_TYPES if filters.type_key in ("", spec.key)]
    parts = []
    for spec in specs:
        translations = spec.model._parler_meta.root_model.objects.filter(master=OuterRef("pk"))
        parts.append(
            _filtered(actor, spec, filters)
            .annotate(
                sort_type=Value(CONTENT_TYPES.index(spec), output_field=IntegerField()),
                sort_updated=F("updated_at"),
                sort_published=F("published_at"),
                sort_title=Lower(
                    Coalesce(
                        Subquery(translations.filter(language_code=get_language()).values("title")[:1]),
                        Subquery(translations.order_by("language_code").values("title")[:1]),
                        Value(""),
                        output_field=CharField(),
                    )
                ),
            )
            .values("pk", "sort_type", "sort_updated", "sort_published", "sort_title")
        )
    merged = parts[0].union(*parts[1:], all=True) if len(parts) > 1 else parts[0]
    page = Paginator(merged.order_by(*SORTS[filters.sort]), PAGE_SIZE).get_page(page_number)
    page.rows = build_rows([(CONTENT_TYPES[row["sort_type"]], row["pk"]) for row in page.object_list])
    return page


def build_rows(references) -> list[ContentRow]:
    """``(spec, pk)`` pairs to rows, in the given order."""
    loaded = {}
    online = {}
    for spec in {spec for spec, _pk in references}:
        pks = [pk for other, pk in references if other is spec]
        queryset = (
            spec.model._default_manager.filter(pk__in=pks)
            .order_by()
            .select_related("author", "reviewed_by")
            .prefetch_related("translations")
        )
        loaded[spec.key] = {obj.pk: obj for obj in queryset}
        online[spec.key] = public_ids(spec.model, pks)
    rows = []
    for spec, pk in references:
        obj = loaded[spec.key].get(pk)
        if obj is not None:
            rows.append(build_row(spec, obj, is_public=pk in online[spec.key]))
    return rows


def build_row(spec: ContentType, obj, *, is_public: bool | None = None) -> ContentRow:
    if is_public is None:
        is_public = bool(public_ids(spec.model, [obj.pk]))
    title, language = best_title(obj)
    return ContentRow(
        spec=spec,
        obj=obj,
        title=title,
        title_language=language,
        is_public=is_public,
        languages=language_states(obj, is_public=is_public),
    )


def status_counts(actor: EditorialActor) -> dict[str, int]:
    """Own content per status, plus ``online``. Each number equals the length
    of the list it links to, because both use :func:`_filtered`."""
    counts = {
        status: sum(
            _filtered(actor, spec, ContentFilter(status=status)).count() for spec in CONTENT_TYPES
        )
        for status in STATUSES
    }
    counts["online"] = sum(
        _filtered(actor, spec, ContentFilter(online="yes")).count() for spec in CONTENT_TYPES
    )
    counts["total"] = sum(counts[status] for status in STATUSES)
    return counts


def recent_rows(actor: EditorialActor, limit: int = 5) -> list[ContentRow]:
    return content_page(actor, ContentFilter(), 1).rows[:limit]


# --- reviews -----------------------------------------------------------------


def review_queue(actor: EditorialActor, spec: ContentType):
    """Submitted content of other people. The badge counts exactly this."""
    queryset = spec.model._default_manager.filter(status="review").order_by()
    if not actor.is_editor:
        return queryset.none()
    return queryset.exclude(author=actor.user)


def review_count(actor: EditorialActor) -> int:
    if not actor.is_editor:
        return 0
    return sum(review_queue(actor, spec).count() for spec in CONTENT_TYPES)


def review_rows(actor: EditorialActor, type_key: str = "") -> list[ContentRow]:
    """Longest waiting first."""
    references = [
        (spec, pk, submitted)
        for spec in CONTENT_TYPES
        if type_key in ("", spec.key)
        for pk, submitted in review_queue(actor, spec).values_list("pk", "submitted_for_review_at")
    ]
    references.sort(key=lambda ref: (ref[2] is None, ref[2]) if ref[2] else (True, 0))
    return build_rows([(spec, pk) for spec, pk, _submitted in references])


# --- notifications -----------------------------------------------------------


def offered_notifications(user):
    """Unread results for content that still has a place in the Studio."""
    models = [spec.model for spec in CONTENT_TYPES]
    types = DjangoContentType.objects.get_for_models(*models).values()
    return unread_notifications(user).filter(content_type__in=types)


def unread_count(actor: EditorialActor) -> int:
    return offered_notifications(actor.user).count() if actor.has_role else 0
