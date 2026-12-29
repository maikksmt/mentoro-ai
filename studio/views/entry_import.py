"""One address for taking over a prepared entry: a page for people, JSON for
the editorial skills. Both use the session of the signed-in account."""
from __future__ import annotations

from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import redirect
from django.utils.text import get_valid_filename
from django.utils.translation import get_language
from django.utils.translation import gettext as _

from core.editorial_actions import EditorialAction
from studio.access import ContentObjectView, EditorialView
from studio.entry_format import MAX_BYTES, FormatError, read
from studio.entry_import import ImportRefused, Mode, export_entry, import_entry
from studio.messages import DONE, planned_date
from studio.templatetags.studio import person


class EntryImportView(EditorialView):
    nav = "content"
    http_method_names = ("get", "post")

    def get(self, request):
        return self.page()

    def post(self, request):
        machine = request.content_type == "application/json"
        try:
            mode = Mode(request.GET.get("do", "") if machine else request.POST.get("do", "check"))
        except ValueError:
            return JsonResponse({"ok": False, "code": "mode", "reason": "do: check, draft, submit"}, status=400)
        text = ""
        try:
            text = self.content(request, machine)
            outcome = import_entry(read(text), actor=request.user, mode=mode, reopen=not machine and "reopen" in request.POST)
        except FormatError as error:
            return self.refused(machine, text, ImportRefused("format", problems=error.problems, status=400))
        except ImportRefused as refused:
            return self.refused(machine, text, refused)
        if machine:
            return JsonResponse({"ok": True, "checked_only": mode == Mode.CHECK, **outcome.as_json()})
        if mode == Mode.CHECK:
            return self.page(text=text, outcome=outcome, reopen="reopen" in request.POST)
        messages.success(request, self.done(outcome, mode))
        return redirect(outcome.addresses[get_language()])

    @staticmethod
    def content(request, machine: bool) -> str:
        too_large = ImportRefused("too_large", _("The file is too large. At most 1 MB is possible."), status=413)
        if machine:
            if int(request.META.get("CONTENT_LENGTH") or 0) > MAX_BYTES:
                raise too_large
            content = request.body
        elif upload := request.FILES.get("file"):
            if upload.size > MAX_BYTES:
                raise too_large
            content = upload.read()
        else:
            content = request.POST.get("text", "").strip().encode("utf-8", "replace")
            if not content:
                raise ImportRefused("empty", _("Please choose a file or paste its content."), status=400)
            if len(content) > MAX_BYTES:
                raise too_large
        try:
            return content.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise ImportRefused("format", _("This is not a text file in UTF-8."), status=400) from None

    @staticmethod
    def done(outcome, mode) -> str:
        if outcome.result == "exists":
            return _("This entry exists already, with exactly this content. Nothing was saved again.")
        if mode == Mode.SUBMIT:
            return DONE[EditorialAction.SUBMIT_FOR_REVIEW]
        if outcome.result == "unchanged":
            return _("Nothing changed, everything is already saved.")
        return _("Both languages are saved as a draft.")

    def refused(self, machine: bool, text: str, refused: ImportRefused):
        if not machine:
            return self.page(text=text, refused=refused, status=refused.status)
        return JsonResponse(
            {
                "ok": False, "code": refused.code, "reason": str(refused.message),
                "problems": [problem.as_json() for problem in refused.problems],
                "matches": [match.as_json() for match in refused.matches], **refused.facts,
            },
            status=refused.status,
        )

    def page(self, *, status=200, **context):
        return self.render("content/import.html", context, status=status)


class EntryExportView(ContentObjectView):
    """The entry as a file. ``?details`` adds what the format leaves out on
    purpose because an import must not set it."""

    http_method_names = ("get",)

    def get(self, request, type_key, pk):
        entry = export_entry(self.obj)
        if "details" in request.GET:
            planned = planned_date(self.obj) if self.obj.publish_at else ""
            return JsonResponse({"ok": True, "entry": entry, "status": self.obj.status, "author": person(self.obj.author), "planned": planned})
        response = JsonResponse(entry, json_dumps_params={"ensure_ascii": False, "indent": 2})
        name = get_valid_filename(f"{entry['type']}-{self.obj.pk}.json")
        response["Content-Disposition"] = f'attachment; filename="{name}"'
        return response
