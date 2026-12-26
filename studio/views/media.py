"""
The image library.

Everybody sees their own uploads plus the shared library - images an admin
provided. Other people's uploads stay invisible: they may belong to drafts.
Admins see everything.
"""
from __future__ import annotations

import io
import uuid
from pathlib import PurePath

from django import forms
from django.conf import settings
from django.contrib import messages
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.paginator import Paginator
from django.db.models import Q, TextField
from django.db.models.functions import Cast
from django.http import Http404, JsonResponse
from django.shortcuts import redirect
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from easy_thumbnails.exceptions import EasyThumbnailsError
from easy_thumbnails.files import get_thumbnailer
from filer.models import Image as FilerImage
from PIL import Image

from core.authz import admin_group_names
from studio.access import EditorialView
from studio.content_types import CONTENT_TYPES
from studio.forms.fields import style_fields

#: Raster formats a browser shows safely. SVG is not among them on purpose: it
#: can contain scripts. The stored extension follows the decoded content, never
#: the name or type the browser claims.
UPLOAD_FORMATS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}
#: Decoding limit; far beyond anything useful on a page.
MAX_PIXELS = 50_000_000


def upload_limit() -> int:
    return settings.TINYMCE_UPLOAD_MAX_BYTES


def visible_images(actor):
    images = FilerImage.objects.select_related("owner").order_by("-uploaded_at", "-pk")
    if actor.is_admin:
        return images
    shared = Q(is_public=True) & (
        Q(owner=None)
        | Q(owner__is_superuser=True)
        | Q(owner__groups__name__in=admin_group_names())
    )
    return images.filter(Q(owner=actor.user) | shared).distinct()


def detect_extension(file) -> str | None:
    """The safe extension of a fully decodable image, else ``None``."""
    try:
        image = Image.open(file)
        if image.width * image.height > MAX_PIXELS:
            return None
        image.verify()
        # `verify()` leaves the file unusable for decoding.
        file.seek(0)
        image = Image.open(file)
        image.load()
    except Exception:  # noqa: BLE001 - whatever fails here is not a valid image
        return None
    return UPLOAD_FORMATS.get(image.format)


def store_image(file, *, owner, alt: str = "") -> FilerImage:
    """Raises ``ValueError`` with a message for the person uploading."""
    if file.size > upload_limit():
        raise ValueError(
            _("The image is too large. The limit is %(size)s MB.") % {"size": upload_limit() // (1024 * 1024)}
        )
    extension = detect_extension(file)
    if extension is None:
        raise ValueError(_("This is not a usable image. Please upload a JPG, PNG or WebP file."))
    file.seek(0)
    original = PurePath(file.name).stem[:120] or _("Image")
    content = SimpleUploadedFile(f"{uuid.uuid4().hex}.{extension}", io.BytesIO(file.read()).getvalue())
    return FilerImage.objects.create(
        owner=owner, file=content, name=original, original_filename=f"{original}.{extension}",
        default_alt_text=alt[:255], is_public=True,
    )


def thumbnail_url(image) -> str:
    try:
        return get_thumbnailer(image.file).get_thumbnail({"size": (480, 480), "upscale": False}).url
    except (EasyThumbnailsError, OSError, ValueError):
        # File missing or unreadable: the entry must still be manageable.
        return image.url or ""


def image_page(request, actor):
    query = request.GET.get("q", "").replace("\x00", "").strip()[:100]
    images = visible_images(actor)
    if query:
        images = images.filter(
            Q(name__icontains=query) | Q(original_filename__icontains=query) | Q(default_alt_text__icontains=query)
        )
    if request.GET.get("own") == "1":
        images = images.filter(owner=actor.user)
    page = Paginator(images, 24).get_page(request.GET.get("page"))
    for image in page.object_list:
        image.preview = thumbnail_url(image)
        image.may_change = may_change(actor, image)
    return page, query


def may_change(actor, image) -> bool:
    return actor.is_admin or image.owner_id == actor.user.pk


class MediaLibraryView(EditorialView):
    nav = "media"

    def get(self, request):
        page, query = image_page(request, self.actor)
        return self.render(
            "media/library.html",
            {"page": page, "q": query, "own": request.GET.get("own") == "1", "limit_mb": upload_limit() // (1024 * 1024)},
        )

    def post(self, request):
        """Upload from the library page, several files at once."""
        files = request.FILES.getlist("files")[:20]
        if not files:
            messages.error(request, _("Please choose at least one image."))
        stored = 0
        for file in files:
            try:
                store_image(file, owner=request.user)
                stored += 1
            except ValueError as error:
                messages.error(request, f"{file.name}: {error}")
        if stored:
            messages.success(request, _("%(count)s uploaded. Add a description so everybody can use the images.") % {"count": stored})
        return redirect("studio:media")


class MediaPickerView(EditorialView):
    """The library as a fragment for the editor's image dialog."""

    def get(self, request):
        page, query = image_page(request, self.actor)
        return self.render("media/picker.html", {"page": page, "q": query})


class MediaUploadView(EditorialView):
    """Upload from inside the editor (dialog, paste, drag and drop)."""

    http_method_names = ("post",)

    def post(self, request):
        file = request.FILES.get("file")
        if file is None:
            return JsonResponse({"error": _("Please choose at least one image.")}, status=400)
        try:
            image = store_image(file, owner=request.user, alt=request.POST.get("alt", ""))
        except ValueError as error:
            return JsonResponse({"error": str(error)}, status=400)
        return JsonResponse({"location": image.url, "alt": image.default_alt_text or ""})


class ImageForm(forms.ModelForm):
    class Meta:
        model = FilerImage
        fields = ("name", "default_alt_text")
        labels = {"name": gettext_lazy("Name"), "default_alt_text": gettext_lazy("Description (alt text)")}  # noqa: RUF012
        help_texts = {  # noqa: RUF012
            "default_alt_text": gettext_lazy("What can be seen in the image? Read aloud to people who cannot see it."),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        style_fields(self)


class MediaDetailView(EditorialView):
    nav = "media"

    def image(self, pk):
        image = visible_images(self.actor).filter(pk=pk).first()
        if image is None:
            raise Http404
        return image

    def show(self, image, form, *, status=200):
        return self.render(
            "media/detail.html",
            {
                "image": image, "form": form, "may_change": may_change(self.actor, image),
                "may_delete": self.actor.is_admin, "usages": usages(image) if self.actor.is_admin else [],
            },
            status=status,
        )

    def get(self, request, pk):
        image = self.image(pk)
        return self.show(image, ImageForm(instance=image))

    def post(self, request, pk):
        image = self.image(pk)
        if not may_change(self.actor, image):
            raise Http404
        form = ImageForm(request.POST, instance=image)
        if not form.is_valid():
            return self.show(image, form, status=422)
        form.save()
        messages.success(request, _("Saved."))
        return redirect("studio:media")


class MediaDeleteView(MediaDetailView):
    http_method_names = ("post",)

    def post(self, request, pk):
        image = self.image(pk)
        if not self.actor.is_admin:
            raise Http404
        if usages(image):
            messages.error(request, _("This image is still used and was not deleted."))
            return redirect("studio:media_detail", pk)
        image.delete()
        messages.success(request, _("Deleted."))
        return redirect("studio:media")


def usages(image) -> list[str]:
    """Content whose draft or published version embeds ``image``."""
    url = image.url
    if not url:
        return []
    found = []
    for spec in CONTENT_TYPES:
        model = spec.model
        condition = Q()
        targets = [("", model)]
        if hasattr(model, "sections"):
            section = model._meta.get_field("sections").related_model
            targets += [("sections__", section), ("sections__items__", section._meta.get_field("items").related_model)]
        if hasattr(model, "tool_entries"):
            targets.append(("tool_entries__", model._meta.get_field("tool_entries").related_model))
        for path, target in targets:
            for name in ("intro", "body", "outro", "teaser", "summary", "pros", "cons", "special"):
                if name in target._parler_meta.get_translated_fields():
                    condition |= Q(**{f"{path}translations__{name}__contains": url})
        snapshots = ["live_i18n", "live_structure"] + (["live_entries"] if hasattr(model, "live_entries") else [])
        queryset = model._default_manager.order_by().annotate(
            **{f"{name}_text": Cast(name, TextField()) for name in snapshots}
        )
        for name in snapshots:
            condition |= Q(**{f"{name}_text__contains": url})
        found += [str(obj) for obj in queryset.filter(condition).distinct("pk").order_by("pk")]
    return found
