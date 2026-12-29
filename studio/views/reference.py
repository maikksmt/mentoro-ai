"""
AI tools, categories, glossary and tags.

No owner and no review here: Django's model permissions decide, exactly as they
did in the admin. Every save leaves a revision with user and comment, because
the admin's own change log no longer covers it.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field

import reversion
from django.contrib import messages
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Count, F, Q
from django.http import Http404
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.functional import Promise
from django.utils.translation import get_language, gettext_lazy
from django.utils.translation import gettext as _
from taggit.models import Tag

from catalog.deletion import comparisons_using
from catalog.models import Category, Tool
from core.editorial_content import ContentConflict
from core.editorial_preview import has_saved_translation
from core.editorial_revisions import history, version_for
from core.reference_revisions import (
    content_token,
    current_payload,
    keep_in_history,
    restore,
    stored_payload,
)
from glossary.models import GlossaryTerm
from prompts.models import Prompt
from studio.access import StudioView
from studio.documents import compare
from studio.forms.reference import CategoryEditor, GlossaryEditor, TagEditor, ToolEditor
from studio.reference_documents import build_reference_document
from studio.state import CONTENT_LANGUAGES, preferred_language
from studio.views.content import edited_language
from studio.views.revisions import event_label


@dataclass
class Entry:
    """One line of a list."""

    title: str
    url: str
    details: list = field(default_factory=list)
    languages: list = field(default_factory=list)
    badge: str | Promise = ""


class ReferenceView(StudioView):
    """Subclasses name the model; everything asks ``can_reference`` for it."""

    model: type
    editor: type
    title: str | Promise
    new_label: str | Promise
    template = "reference/simple_form.html"
    search_fields: tuple[str, ...] = ()
    is_versioned = True
    can_translate = True

    def allowed(self, action: str) -> bool:
        meta = self.model._meta
        return self.actor.can_reference(action, meta.app_label, meta.model_name)

    @property
    def list_url(self) -> str:
        return reverse(f"studio:{self.nav}")

    def rights(self) -> dict:
        return {name: self.allowed(name) for name in ("add", "change", "delete")}


class ReferenceListView(ReferenceView):
    def has_access(self) -> bool:
        return super().has_access() and self.allowed("view")

    def queryset(self):
        return self.model.objects.prefetch_related("translations").order_by("-pk")

    def get(self, request):
        query = request.GET.get("q", "").replace("\x00", "").strip()[:100]
        queryset = self.queryset()
        if query:
            condition = Q()
            for name in self.search_fields:
                condition |= Q(**{f"{name}__icontains": query})
            queryset = queryset.filter(pk__in=self.model.objects.filter(condition).values("pk"))
        page = Paginator(queryset, 25).get_page(request.GET.get("page"))
        return self.render(
            "reference/list.html",
            {
                "title": self.title,
                "new_label": self.new_label,
                "new_url": reverse(f"studio:{self.nav}_new"),
                **self.filter_context(),
                "entries": [self.entry(obj) for obj in page.object_list],
                "page": page,
                "q": query,
                "rights": self.rights(),
            },
        )

    def filter_context(self) -> dict:
        """For a list that can be narrowed by more than the search."""
        return {}

    def edit_url(self, obj) -> str:
        return reverse(f"studio:{self.nav}_edit", args=(obj.pk,))

    def entry(self, obj) -> Entry:
        return Entry(str(obj), self.edit_url(obj), self.details(obj), _languages(obj))

    def details(self, obj) -> list:
        return []


def _languages(obj) -> list:
    stored = {row.language_code for row in obj.translations.all()}
    return [(code, code in stored) for code in CONTENT_LANGUAGES]


class ReferenceEditView(ReferenceView):
    """Create (without ``pk``) and change."""

    def has_access(self) -> bool:
        if not super().has_access():
            return False
        needed = "change" if self.kwargs.get("pk") else "add"
        if self.request.method == "GET" and needed == "change":
            needed = "view"
        return self.allowed(needed)

    def load(self, pk, *, lock=False):
        if pk is None:
            return self.model()
        queryset = self.model.objects.order_by()
        obj = (queryset.select_for_update() if lock else queryset).filter(pk=pk).first()
        if obj is None:
            raise Http404
        return obj

    def token(self, obj) -> str:
        """What the form was opened with, to notice changes by others."""
        if obj.pk is None:
            return ""
        return content_token(obj) if self.is_versioned else f"{obj.name}/{obj.slug}"

    def languages(self, obj):
        return [(code, bool(obj.pk) and has_saved_translation(obj, code)) for code in CONTENT_LANGUAGES]

    def get(self, request, pk=None):
        language = edited_language(request, get_language())
        return self.show(self.editor(self.load(pk), language))

    def show(self, editor, *, status=200, **extra):
        obj = editor.obj
        return self.render(
            self.template,
            {
                "title": str(obj) if obj.pk else self.new_label,
                "section_title": self.title,
                "list_url": self.list_url,
                "editor": editor,
                "obj": obj,
                "language": editor.language,
                "languages": self.languages(obj) if editor.has_languages else [],
                "token": self.token(obj),
                "rights": self.rights(),
                "can_save": self.allowed("change" if obj.pk else "add"),
                "delete_url": reverse(f"studio:{self.nav}_delete", args=(obj.pk,)) if obj.pk else "",
                "history_url": reverse(f"studio:{self.nav}_history", args=(obj.pk,)) if obj.pk and self.is_versioned else "",
                **extra,
            },
            status=status,
        )

    def post(self, request, pk=None):
        language = edited_language(request, get_language())
        try:
            saved, response = self.save(request, pk, language)
        except IntegrityError:
            # Someone took the same address or link between check and save.
            editor = self.editor(self.load(pk), language, request.POST, request.FILES)
            editor.is_valid()
            return self.show(editor, status=409, form_error=_("Somebody else saved a matching entry at the same moment. Please check your input and save again."))
        if response is not None:
            return response
        messages.success(request, _("Saved."))
        return redirect(self.saved_url(saved, language))

    def save(self, request, pk, language):
        """``(saved object, None)`` or ``(None, page explaining the problem)``."""
        saved = None
        with transaction.atomic():
            obj = self.load(pk, lock=True)
            if obj.pk is None and not self.allowed("add"):
                raise PermissionDenied
            token = self.token(obj)
            conflict = pk is not None and request.POST.get("token", "") != token
            editor = self.editor(obj, language, request.POST, request.FILES)
            valid = editor.is_valid()
            if valid and not conflict:
                saved = self.store(editor)
        if conflict:
            # The page now carries the current token: saving again is the
            # deliberate decision to overwrite.
            return None, self.show(
                editor, status=409,
                form_error=_("Somebody else changed this entry in the meantime. Your input is still here; save again to overwrite the other change."),
            )
        if not valid:
            return None, self.show(
                editor, status=422, form_error=_("Nothing was saved yet. Please check the marked fields.")
            )
        return saved, None

    def store(self, editor):
        if not self.is_versioned:
            return editor.save()
        is_new = editor.obj.pk is None
        if not is_new:
            # The form has already changed the instance, the history needs the row.
            keep_in_history(self.model.objects.get(pk=editor.obj.pk), actor=self.request.user, comment="saved before editing")
        with reversion.create_revision(atomic=False):
            reversion.set_user(self.request.user)
            reversion.set_comment("created" if is_new else "edited")
            saved = editor.save()
            reversion.add_to_revision(saved)
        return saved

    def saved_url(self, obj, language) -> str:
        return f"{reverse(f'studio:{self.nav}_edit', args=(obj.pk,))}?content={language}"


class ReferenceObjectView(ReferenceView):
    """History of one entry: readable for everybody who may open it."""

    def has_access(self) -> bool:
        needed = "view" if self.request.method == "GET" else "change"
        return super().has_access() and self.allowed(needed)

    def setup(self, request, *args, **kwargs):
        super().setup(request, *args, **kwargs)
        self.pk = kwargs["pk"]

    def load(self):
        obj = self.model.objects.filter(pk=self.pk).first()
        if obj is None:
            raise Http404
        return obj

    def url(self, name, *args) -> str:
        return reverse(f"studio:{self.nav}_{name}", args=(self.pk, *args))


class ReferenceHistoryView(ReferenceObjectView):
    def get(self, request, pk):
        obj = self.load()
        page = Paginator(history(obj), 20).get_page(request.GET.get("page"))
        for version in page.object_list:
            version.event = event_label(version.revision.comment)
            version.url = self.url("version", version.pk)
        return self.render(
            "content/history.html",
            {
                "page": page,
                "back_url": self.url("edit"),
                "back_label": str(obj),
                "lead": _("Every saved version. Open one to read it, compare it with the current state or restore it."),
            },
        )


class ReferenceVersionView(ReferenceObjectView):
    def version(self, obj, version_id):
        version = version_for(obj, version_id)
        if version is None:
            raise Http404
        return version

    def get(self, request, pk, version_id):
        obj = self.load()
        version = self.version(obj, version_id)
        version.event = event_label(version.revision.comment)
        payload, current = stored_payload(version), current_payload(obj)
        # Not recorded means "unknown", and restoring leaves it alone.
        current = {name: value for name, value in current.items() if name in payload}
        codes = [row["language_code"] for row in payload.get("translations", ())]
        language = preferred_language(codes, request.GET.get("content")) or CONTENT_LANGUAGES[0]
        document = build_reference_document(self.model, payload, language)
        return self.render(
            "reference/version.html",
            {
                "obj": obj,
                "back_url": self.url("history"),
                "version": version,
                "languages": codes,
                "language": language,
                "document": document,
                "changes": compare(document, build_reference_document(self.model, current, language)),
                "later_languages": [
                    row["language_code"] for row in current.get("translations", ())
                    if row["language_code"] not in codes
                ],
                "visibility_note": self.model is Tool,
                "can_restore": self.allowed("change"),
                "token": content_token(obj),
            },
        )

    def post(self, request, pk, version_id):
        obj = self.load()
        try:
            changed = restore(
                obj, self.version(obj, version_id),
                actor=request.user, expected_token=request.POST.get("token", ""),
            )
        except ContentConflict:
            messages.error(request, _("Something changed since you opened this page. Please check the current state and try again."))
            return redirect(self.url("version", version_id))
        if changed:
            messages.success(request, _("The earlier version is current again."))
        else:
            messages.info(request, _("This version is identical to the current state."))
        return redirect(self.url("edit"))


class ReferenceDeleteView(ReferenceView):
    def has_access(self) -> bool:
        return super().has_access() and self.allowed("delete")

    def load(self, pk):
        obj = self.model.objects.filter(pk=pk).first()
        if obj is None:
            raise Http404
        return obj

    def blockers(self, obj) -> list:
        return []

    def consequences(self, obj) -> str:
        return ""

    def get(self, request, pk):
        obj = self.load(pk)
        return self.render(
            "reference/delete.html",
            {
                "obj": obj, "blockers": self.blockers(obj), "consequences": self.consequences(obj),
                "list_url": self.list_url, "section_title": self.title,
            },
        )

    def post(self, request, pk):
        obj = self.load(pk)
        with transaction.atomic():
            # Lock first: an entry added right now must not slip past the check.
            self.model.objects.order_by().select_for_update().filter(pk=pk).first()
            if self.blockers(obj):
                messages.error(request, _("This entry is still in use and was not deleted."))
                return redirect(reverse(f"studio:{self.nav}_delete", args=(pk,)))
            if self.is_versioned:
                with reversion.create_revision(atomic=False):
                    reversion.set_user(request.user)
                    reversion.set_comment("deleted")
                    reversion.add_to_revision(obj)
            obj.delete()
        messages.success(request, _("Deleted."))
        return redirect(self.list_url)


# --- AI tools ----------------------------------------------------------------


class ToolMixin:
    nav = "tools"
    model = Tool
    editor = ToolEditor
    title = gettext_lazy("AI tools")
    new_label = gettext_lazy("New AI tool")
    template = "reference/tool_form.html"
    search_fields = (
        "translations__name", "vendor", "translations__short_description", "translations__long_description",
    )


class ToolListView(ToolMixin, ReferenceListView):
    def queryset(self):
        tools = super().queryset().order_by("-updated_at", "-pk")
        return tools.filter(prompt_input="") if self.only_unclassified else tools

    @property
    def only_unclassified(self) -> bool:
        return self.request.GET.get("prompts") == "open"

    def filter_context(self):
        return {
            "toggle": {
                "name": "prompts", "value": "open", "active": self.only_unclassified,
                "label": _("Only tools without a decision on prompts"),
            },
            "extra_query": "prompts=open&" if self.only_unclassified else "",
        }

    def details(self, obj):
        details = [obj.vendor, obj.get_pricing_model_display()]
        if obj.takes_no_prompts:
            details.append(_("takes no prompts"))
        if obj.is_featured:
            details.append(_("on the homepage"))
        return [text for text in details if text]

    def entry(self, obj):
        entry = super().entry(obj)
        if obj.published_at > timezone.now():
            entry.badge = _("hidden until %(date)s") % {"date": date_format(timezone.localtime(obj.published_at), "SHORT_DATE_FORMAT")}
        return entry


class ToolEditView(ToolMixin, ReferenceEditView):
    pass


class ToolHistoryView(ToolMixin, ReferenceHistoryView):
    pass


class ToolVersionView(ToolMixin, ReferenceVersionView):
    pass


class ToolDeleteView(ToolMixin, ReferenceDeleteView):
    def blockers(self, obj):
        return [str(comparison) for comparison in comparisons_using(obj)]

    def consequences(self, obj):
        return _("Its pricing plans and affiliate programmes are deleted as well. Content that mentions the tool stays, without the link.")


# --- categories --------------------------------------------------------------


class CategoryMixin:
    nav = "categories"
    model = Category
    editor = CategoryEditor
    title = gettext_lazy("Categories")
    new_label = gettext_lazy("New category")
    search_fields = ("translations__name", "translations__description")


class CategoryListView(CategoryMixin, ReferenceListView):
    def queryset(self):
        return super().queryset().annotate(
            tool_total=Count("tools", distinct=True), guide_total=Count("guide", distinct=True),
            example_total=Count("usecases", distinct=True),
        )

    def details(self, obj):
        details = [_("%(count)s tools") % {"count": obj.tool_total}]
        if obj.guide_total:
            details.append(_("%(count)s guides") % {"count": obj.guide_total})
        if obj.example_total:
            details.append(_("%(count)s practical examples") % {"count": obj.example_total})
        return details


class CategoryEditView(CategoryMixin, ReferenceEditView):
    pass


class CategoryHistoryView(CategoryMixin, ReferenceHistoryView):
    pass


class CategoryVersionView(CategoryMixin, ReferenceVersionView):
    pass


class CategoryDeleteView(CategoryMixin, ReferenceDeleteView):
    def consequences(self, obj):
        return _("Tools and guides stay, they are just no longer in this category.")


# --- tags --------------------------------------------------------------------


class TagMixin:
    nav = "tags"
    model = Tag
    editor = TagEditor
    title = gettext_lazy("Tags")
    new_label = gettext_lazy("New tag")
    search_fields = ("name", "slug")
    is_versioned = False


class TagListView(TagMixin, ReferenceListView):
    def queryset(self):
        # Tools may still carry tags from before, but nothing reads them.
        prompts = Q(taggit_taggeditem_items__content_type=ContentType.objects.get_for_model(Prompt))
        return Tag.objects.annotate(uses=Count("taggit_taggeditem_items", filter=prompts)).order_by("name")

    def entry(self, obj):
        return Entry(obj.name, self.edit_url(obj), [_("%(count)s prompts") % {"count": obj.uses}])


class TagEditView(TagMixin, ReferenceEditView):
    pass


class TagDeleteView(TagMixin, ReferenceDeleteView):
    def consequences(self, obj):
        return _("Prompts and tools stay, they just lose this tag.")


# --- glossary ----------------------------------------------------------------


class GlossaryMixin:
    nav = "glossary"
    model = GlossaryTerm
    editor = GlossaryEditor
    title = gettext_lazy("Glossary")
    new_label = gettext_lazy("New glossary term")
    template = "reference/glossary_form.html"
    search_fields = ("term", "short_definition", "long_definition")


class GlossaryListView(GlossaryMixin, ReferenceListView):
    """One line per term; its languages are separate rows of one group."""

    def queryset(self):
        # The row in the interface language represents the group if there is one.
        first = (
            GlossaryTerm.objects.annotate(own=Q(language=get_language()))
            .order_by("translation_group", F("own").desc(), "language")
            .distinct("translation_group")
        )
        return GlossaryTerm.objects.filter(pk__in=first.values("pk")).order_by("term", "pk")

    def get(self, request):
        self.group_languages = {}
        for group, language in GlossaryTerm.objects.order_by().values_list("translation_group", "language"):
            self.group_languages.setdefault(group, set()).add(language)
        return super().get(request)

    def entry(self, obj):
        stored = self.group_languages.get(obj.translation_group, set())
        return Entry(
            obj.term,
            f"{self.edit_url(obj)}?content={obj.language}",
            [obj.category] if obj.category else [],
            [(code, code in stored) for code in CONTENT_LANGUAGES],
        )


def _topic_in(language: str, term: GlossaryTerm) -> str:
    """What the topic of ``term`` is called in another language, going by the
    terms that exist in both. Empty if none does: a German topic on an English
    term would open a topic of its own."""
    siblings = GlossaryTerm.objects.filter(
        language=term.language, category=term.category
    ).values("translation_group")
    topic = (
        GlossaryTerm.objects.filter(language=language, translation_group__in=siblings).exclude(category="")
        .order_by().values("category").annotate(uses=Count("pk")).order_by("-uses", "category").first()
    )
    return topic["category"] if topic and term.category else ""


class GlossaryEditView(GlossaryMixin, ReferenceEditView):
    """``pk`` names any row of the group, ``?content=`` the language. A missing
    language opens as an empty form that joins the same group."""

    def load(self, pk, *, lock=False):
        anchor = super().load(pk, lock=lock)
        default = anchor.language if anchor.pk else get_language()
        language = edited_language(self.request, default if default in CONTENT_LANGUAGES else CONTENT_LANGUAGES[0])
        if anchor.pk is None:
            return GlossaryTerm(language=language, translation_group=uuid.uuid4())
        if anchor.language == language:
            return anchor
        queryset = GlossaryTerm.objects.order_by()
        row = (queryset.select_for_update() if lock else queryset).filter(
            translation_group=anchor.translation_group, language=language
        ).first()
        return row or GlossaryTerm(
            language=language, translation_group=anchor.translation_group,
            category=_topic_in(language, anchor),
        )

    def get(self, request, pk=None):
        obj = self.load(pk)
        return self.show(self.editor(obj, obj.language))

    def languages(self, obj):
        stored = set(
            GlossaryTerm.objects.filter(translation_group=obj.translation_group).values_list("language", flat=True)
        )
        return [(code, code in stored) for code in CONTENT_LANGUAGES]


class GlossaryHistoryView(GlossaryMixin, ReferenceHistoryView):
    pass


class GlossaryVersionView(GlossaryMixin, ReferenceVersionView):
    pass


class GlossaryDeleteView(GlossaryMixin, ReferenceDeleteView):
    def consequences(self, obj):
        return _("Only this language version is deleted.")
