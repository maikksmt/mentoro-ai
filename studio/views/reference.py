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
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Count, F, Q
from django.http import Http404
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.functional import Promise
from django.utils.translation import get_language, gettext_lazy
from django.utils.translation import gettext as _
from taggit.models import Tag

from catalog.deletion import comparisons_using
from catalog.models import Category, Tool
from core.editorial_preview import has_saved_translation
from glossary.models import GlossaryTerm
from studio.access import StudioView
from studio.forms.reference import CategoryEditor, GlossaryEditor, TagEditor, ToolEditor
from studio.state import CONTENT_LANGUAGES
from studio.views.content import edited_language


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
                "entries": [self.entry(obj) for obj in page.object_list],
                "page": page,
                "q": query,
                "rights": self.rights(),
            },
        )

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
        """Conflict detection by modification time, where the model has one."""
        stamp = getattr(obj, "updated_at", None)
        return stamp.isoformat() if obj.pk and stamp else ""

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
        with reversion.create_revision(atomic=False):
            reversion.set_user(self.request.user)
            reversion.set_comment("edited" if editor.obj.pk else "created")
            saved = editor.save()
            reversion.add_to_revision(saved)
        return saved

    def saved_url(self, obj, language) -> str:
        return f"{reverse(f'studio:{self.nav}_edit', args=(obj.pk,))}?content={language}"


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
        return super().queryset().order_by("-updated_at", "-pk")

    def details(self, obj):
        details = [obj.vendor, obj.get_pricing_model_display()]
        if obj.is_featured:
            details.append(_("highlighted"))
        return [text for text in details if text]

    def entry(self, obj):
        entry = super().entry(obj)
        if obj.published_at > timezone.now():
            entry.badge = _("scheduled")
        return entry


class ToolEditView(ToolMixin, ReferenceEditView):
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
        return super().queryset().annotate(tool_total=Count("tools", distinct=True))

    def details(self, obj):
        return [_("%(count)s tools") % {"count": obj.tool_total}]


class CategoryEditView(CategoryMixin, ReferenceEditView):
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
        return Tag.objects.annotate(uses=Count("taggit_taggeditem_items")).order_by("name")

    def entry(self, obj):
        return Entry(obj.name, self.edit_url(obj), [_("used %(count)s times") % {"count": obj.uses}])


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
            language=language, translation_group=anchor.translation_group, category=anchor.category
        )

    def get(self, request, pk=None):
        obj = self.load(pk)
        return self.show(self.editor(obj, obj.language))

    def languages(self, obj):
        stored = set(
            GlossaryTerm.objects.filter(translation_group=obj.translation_group).values_list("language", flat=True)
        )
        return [(code, code in stored) for code in CONTENT_LANGUAGES]


class GlossaryDeleteView(GlossaryMixin, ReferenceDeleteView):
    def consequences(self, obj):
        return _("Only this language version is deleted.")
