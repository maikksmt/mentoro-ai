"""Lists, the editor, preview and everything else around one's own content."""
from __future__ import annotations

from django import forms
from django.contrib import messages
from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.translation import get_language, ngettext
from django.utils.translation import gettext as _

from core.editorial_actions import EditorialAction
from core.editorial_content import (
    ContentConflict,
    content_token,
    creating,
    delete_content,
    editing,
    withdraw_submission,
)
from core.editorial_payload import build_editorial_payload, payload_from_live
from core.editorial_preview import apply_editorial_preview_headers
from core.editorial_revisions import history
from core.editorial_schedule import PLANNABLE, plan_publication
from core.editorial_workflow import (
    Refusal,
    WorkflowRefused,
    available_actions,
    incomplete_languages,
    needs_new_review,
    perform,
    workflow_token,
)
from core.projections import public_content_value_expression
from core.richtext.blueprints import has_placeholders, has_undescribed_images
from core.services import forget_public_inventory
from studio.access import ContentObjectView, EditorialView
from studio.content_types import CONTENT_TYPES, get_content_type
from studio.documents import (
    build_document,
    compare,
    languages_of,
    placeholder_places,
    undescribed_image_places,
)
from studio.forms.content import (
    ContentEditor,
    link_title,
    public_link_targets,
)
from studio.messages import DONE, REFUSED, done_message, planned_date
from studio.queries import STATUSES, ContentFilter, build_row, content_page
from studio.state import CONTENT_LANGUAGES, language_name, preferred_language
from studio.views.dashboard import authors


class ContentListView(EditorialView):
    def get(self, request, type_key: str = ""):
        spec = get_content_type(type_key) if type_key else None
        self.nav = type_key or "content"
        filters = ContentFilter.from_request(request.GET, self.actor, type_key=type_key)
        return self.render(
            "content/list.html",
            {
                "spec": spec,
                "filters": filters,
                "page": content_page(self.actor, filters, request.GET.get("page")),
                "content_types": CONTENT_TYPES,
                "statuses": STATUSES,
                "languages": CONTENT_LANGUAGES,
                "authors": authors() if self.actor.is_admin else (),
            },
        )


class ChooseTypeView(EditorialView):
    nav = "content"

    def get(self, request):
        return self.render("content/choose_type.html", {"content_types": CONTENT_TYPES})


def edited_language(request, default: str) -> str:
    """The language of the *content*, independent of the interface."""
    code = request.POST.get("content_language") or request.GET.get("content") or default
    if code not in CONTENT_LANGUAGES:
        raise Http404
    return code


def editor_url(spec, obj, language: str) -> str:
    url = reverse("studio:content_edit", args=(spec.key, obj.pk))
    return f"{url}?content={language}"


class EditorMixin:
    """Rendering shared by "new" and "edit"."""

    def render_editor(self, editor: ContentEditor, *, token="", status=200, **extra):
        obj = editor.obj
        saved = obj.pk is not None
        actions = available_actions(self.actor, obj) if saved else ()
        row = build_row(self.spec, obj) if saved else None
        others = [code for code in CONTENT_LANGUAGES if code != editor.language]
        reference, places, image_places = None, [], []
        if saved:
            payload = build_editorial_payload(obj)
            if has_placeholders(payload):
                places = placeholder_places(payload)
            if has_undescribed_images(payload):
                image_places = undescribed_image_places(payload)
            code = next((c for c in others if c in languages_of(payload)), None)
            if code:
                reference = {"language": code, "blocks": build_document(payload, code)}
        return self.render(
            "content/editor.html",
            {
                "spec": self.spec,
                "obj": obj,
                "row": row,
                "editor": editor,
                "language": editor.language,
                "languages": CONTENT_LANGUAGES,
                "reference": reference,
                "placeholder_places": places,
                "image_places": image_places,
                "token": token or (content_token(obj) if saved else ""),
                "workflow_token": workflow_token(obj) if saved else "",
                "actions": actions,
                "can_plan": saved and obj.status in PLANNABLE and self.request.user.has_perm("content.publish", obj),
                "now": timezone.now(),
                "main_action": self.main_action(obj, actions) if saved else "",
                "needs_new_review": saved and needs_new_review(obj),
                "incomplete": [language_name(code) for code in incomplete_languages(obj) if code] if saved else [],
                "can_delete": saved and self.actor.can_delete(obj),
                **extra,
            },
            status=status,
        )

    def main_action(self, obj, actions):
        """Short name of the next step, for the bar that stays in view. The
        button itself is in the panel "Next step"."""
        if obj.status == "review" and obj.author_id != self.request.user.pk:
            return _("Review")
        for action, label in (("submit_for_review", _("Submit")), ("publish", _("Publish")), ("approve", _("Approve"))):
            if action in actions:
                return label
        return ""

    def invalid(self, editor: ContentEditor, **extra):
        count = editor.error_count
        editor.form_error = ngettext(
            "Nothing was saved yet: %(count)d field needs your attention.",
            "Nothing was saved yet: %(count)d fields need your attention.",
            count,
        ) % {"count": count}
        return self.render_editor(editor, status=422, **extra)

    def after_save(self, request, obj, language: str, *, saved_message: str):
        """Continue with what the pressed button asked for."""
        if request.POST.get("then") == "submit":
            try:
                perform(
                    obj, EditorialAction.SUBMIT_FOR_REVIEW,
                    actor=request.user, token=workflow_token(obj),
                )
            except WorkflowRefused as refused:
                messages.success(request, saved_message)
                messages.error(request, REFUSED[refused.reason])
            else:
                messages.success(request, DONE[EditorialAction.SUBMIT_FOR_REVIEW])
        else:
            messages.success(request, saved_message)
        return redirect(editor_url(self.spec, obj, language))


class ContentCreateView(EditorMixin, EditorialView):
    def setup(self, request, *args, **kwargs):
        super().setup(request, *args, **kwargs)
        self.spec = get_content_type(kwargs["type_key"])
        self.nav = self.spec.key

    def get(self, request, type_key):
        language = edited_language(request, get_language())
        return self.render_editor(ContentEditor(self.spec.model(author=request.user), language))

    def post(self, request, type_key):
        language = edited_language(request, get_language())
        with creating(self.spec.model, actor=request.user) as session:
            editor = ContentEditor(session.obj, language, request.POST)
            if editor.is_valid():
                editor.save()
            else:
                session.discard()
        if session.discarded:
            return self.invalid(editor)
        obj = self.spec.model._default_manager.get(pk=session.obj.pk)
        return self.after_save(request, obj, language, saved_message=_("Saved as a draft."))


class ContentEditView(EditorMixin, ContentObjectView):
    def default_language(self) -> str:
        return preferred_language(self.obj.get_available_languages()) or get_language()

    def get(self, request, type_key, pk):
        return self.render_editor(ContentEditor(self.obj, edited_language(request, self.default_language())))

    def post(self, request, type_key, pk):
        language = edited_language(request, self.default_language())
        # "Save anyway" carries the token of the version it overwrites, so a
        # third save in between is still noticed.
        overwrite = request.POST.get("overwrite", "")
        token = overwrite or request.POST.get("token", "")
        try:
            with editing(
                self.obj, actor=request.user, expected_token=token, comment=f"edited ({language})"
            ) as session:
                editor = ContentEditor(session.obj, language, request.POST, tolerant=bool(overwrite))
                if editor.is_valid():
                    editor.save()
                else:
                    session.discard()
        except ContentConflict:
            return self.conflict(request, language)
        if session.discarded:
            return self.invalid(editor, token=token)
        obj = self.spec.model._default_manager.get(pk=pk)
        if session.returned_to_draft:
            message = (
                _("Saved as a draft. The published version stays online until you publish again.")
                if session.previous_status == "published"
                else _("Saved. Because the content changed, it is a draft again and needs a new review.")
            )
        elif session.changed:
            message = _("Saved.")
        else:
            message = _("Nothing changed, everything is already saved.")
        return self.after_save(request, obj, language, saved_message=message)

    def conflict(self, request, language):
        """Somebody else saved first. Keep every typed word and let the author
        decide."""
        self.obj = self.spec.model._default_manager.get(pk=self.obj.pk)
        editor = ContentEditor(self.obj, language, request.POST, tolerant=True)
        editor.is_valid()
        latest = history(self.obj).first()
        return self.render_editor(
            editor, status=409, conflict=latest.revision if latest else True,
            token=request.POST.get("token", ""), overwrite_token=content_token(self.obj),
        )


class ContentActionView(ContentObjectView):
    """Workflow buttons on one's own content. Reviews have their own page."""

    http_method_names = ("post",)
    allowed = (
        EditorialAction.SUBMIT_FOR_REVIEW,
        EditorialAction.APPROVE,
        EditorialAction.PUBLISH,
        EditorialAction.ARCHIVE,
        EditorialAction.RESTORE_TO_DRAFT,
    )

    def post(self, request, type_key, pk, action):
        if action == "withdraw":
            try:
                withdrawn = withdraw_submission(
                    self.obj, actor=request.user, expected_token=request.POST.get("token", "")
                )
            except ContentConflict:
                messages.error(request, REFUSED[Refusal.STALE])
            else:
                if withdrawn:
                    messages.success(request, _("Taken back. You can continue editing."))
            return redirect(self.back(request))
        if action in ("plan", "unplan"):
            self.plan(request, remove=action == "unplan")
            return redirect(self.back(request))
        if action not in self.allowed:
            raise Http404
        action = EditorialAction(action)
        try:
            obj = perform(
                self.obj, action, actor=request.user,
                token=request.POST.get("token", ""), note=request.POST.get("note", ""),
            )
        except WorkflowRefused as refused:
            messages.error(request, REFUSED[refused.reason])
        else:
            messages.success(request, done_message(action, obj))
        return redirect(self.back(request))

    def plan(self, request, *, remove: bool):
        date = None
        if not remove:
            # The browser sends local time without a zone; the field reads it
            # in the site's time zone and refuses hours the clock skips.
            try:
                date = forms.DateTimeField().clean(request.POST.get("publish_at", ""))
            except forms.ValidationError:
                messages.error(request, _("Please enter a valid date and time."))
                return
        try:
            obj = plan_publication(self.obj, date, actor=request.user, token=request.POST.get("token", ""))
        except WorkflowRefused as refused:
            messages.error(request, REFUSED[refused.reason])
            return
        if remove:
            messages.success(request, _("The planned date is removed."))
        elif obj.status == "approved":
            messages.success(request, _("Planned. It goes online by itself on %(date)s.") % {"date": planned_date(obj)})
        else:
            messages.success(
                request,
                _("Planned for %(date)s. It only goes online then if it has been approved by that time.")
                % {"date": planned_date(obj)},
            )

    def back(self, request):
        language = request.POST.get("content_language", "")
        if language not in CONTENT_LANGUAGES:
            language = preferred_language(self.obj.get_available_languages()) or get_language()
        return editor_url(self.spec, self.obj, language)


class ContentPreviewView(ContentObjectView):
    """The saved draft in the real public template."""

    def get(self, request, type_key, pk, language):
        if language not in CONTENT_LANGUAGES or language not in self.obj.get_available_languages():
            raise Http404
        with translation.override(language):
            context = self.spec.preview_context(self.obj, language)
            context["preview_edit_url"] = editor_url(self.spec, self.obj, language)
            response = render(request, self.spec.preview_template, context)
        return apply_editorial_preview_headers(response, language)


class PublicPageView(ContentObjectView):
    """Leads to the page visitors see, in the language being edited."""

    def get(self, request, type_key, pk, language):
        row = build_row(self.spec, self.obj)
        if not any(state.code == language and state.public for state in row.languages):
            messages.info(request, _("This language version is not online."))
            return redirect(editor_url(self.spec, self.obj, language if language in CONTENT_LANGUAGES else get_language()))
        with translation.override(language):
            return redirect(self.obj.get_absolute_url(language=language))


class ContentChangesView(ContentObjectView):
    """What the next publication would change on the public page."""

    def get(self, request, type_key, pk):
        row = build_row(self.spec, self.obj)
        if not row.is_public or not self.obj.live_i18n:
            raise Http404
        live, draft = payload_from_live(self.obj), build_editorial_payload(self.obj)
        if "sections" not in live:
            draft.pop("sections", None)
        if "entries" not in live:
            draft.pop("entries", None)
        for name in ("is_starter", "tools", "categories", "tags"):
            if name not in live:
                draft.pop(name, None)
        codes = sorted({*languages_of(live), *languages_of(draft)})
        return self.render(
            "content/changes.html",
            {
                "spec": self.spec,
                "obj": self.obj,
                "row": row,
                "comparisons": [
                    (code, compare(build_document(live, code) if code in languages_of(live) else [],
                                   build_document(draft, code) if code in languages_of(draft) else []))
                    for code in codes
                ],
            },
        )


class ContentDeleteView(ContentObjectView):
    """Final deletion, admins only. Everybody else archives."""

    def has_access(self) -> bool:
        if not super().has_access():
            return False
        if not self.request.user.has_perm("content.delete", self.obj):
            raise Http404
        return True

    def get(self, request, type_key, pk):
        return self.render(
            "content/delete.html",
            {"obj": self.obj, "spec": self.spec, "row": build_row(self.spec, self.obj), "token": workflow_token(self.obj)},
        )

    def post(self, request, type_key, pk):
        title = build_row(self.spec, self.obj).title
        try:
            delete_content(self.obj, actor=request.user, expected_token=request.POST.get("token", ""))
        except ContentConflict:
            messages.error(request, REFUSED[Refusal.STALE])
            return redirect("studio:content_delete", type_key, pk)
        forget_public_inventory()
        messages.success(request, _("“%(title)s” was deleted.") % {"title": title})
        return redirect("studio:content_type", self.spec.key)


class TranslationDeleteView(ContentObjectView):
    """Remove one language version. Same right as deleting content."""

    http_method_names = ("post",)

    def post(self, request, type_key, pk, language):
        if not request.user.has_perm("content.delete", self.obj):
            raise Http404
        stored = self.obj.get_available_languages()
        if language not in stored:
            raise Http404
        if len(stored) < 2:
            messages.error(request, _("The last language version cannot be removed."))
            return redirect(editor_url(self.spec, self.obj, language))
        try:
            with editing(
                self.obj, actor=request.user, comment=f"deleted translation ({language})",
                expected_token=request.POST.get("token", ""),
            ) as session:
                _delete_language(session.obj, language)
                forget_public_inventory()
        except ContentConflict:
            messages.error(request, _("Something changed since you opened this page. Please check the current state and try again."))
            return redirect(editor_url(self.spec, self.obj, language))
        messages.success(request, _("Language version removed."))
        remaining = preferred_language([code for code in stored if code != language])
        return redirect(editor_url(self.spec, self.obj, remaining))


def _delete_language(obj, language: str) -> None:
    """The one edit that also changes the public site: a removed language goes
    offline at once, and adding it again later needs a new publication."""
    targets = [obj]
    for section in obj.sections.all() if hasattr(obj, "sections") else ():
        targets += [section, *section.items.all()]
    if hasattr(obj, "tool_entries"):
        targets += obj.tool_entries.all()
    for target in targets:
        for row in target.translations.filter(language_code=language):
            row.delete()
        target._translations_cache.clear()
    if language in (obj.live_i18n or {}):
        del obj.live_i18n[language]
        type(obj)._default_manager.filter(pk=obj.pk).update(live_i18n=obj.live_i18n)


class LinkLookupView(EditorialView):
    """Pages a guide can link to. Online pages only, so searching reveals
    nothing a visitor could not find."""

    def get(self, request):
        query = request.GET.get("q", "").replace("\x00", "").strip()[:100]
        language = edited_language(request, get_language())
        labels = {
            "guide": _("Guide"), "prompt": _("Prompt"), "usecase": _("Practical Example"),
            "tool": _("AI tool"),
        }
        kinds = [request.GET["kind"]] if request.GET.get("kind") in labels else list(labels)
        results = []
        if len(query) >= 2:
            for kind in kinds:
                targets = public_link_targets(kind, language)
                if kind == "tool":
                    targets = targets.filter(translations__name__icontains=query)
                else:
                    targets = targets.annotate(
                        public_title=public_content_value_expression(
                            targets.model._parler_meta.root_model, "title", language_code=language
                        )
                    ).filter(public_title__icontains=query)
                for obj in targets.order_by("pk").distinct()[:8]:
                    title = link_title(kind, obj, language)
                    results.append({"value": f"{kind}:{obj.pk}", "title": title, "kind": labels[kind]})
        return JsonResponse({"results": results[:20]})
