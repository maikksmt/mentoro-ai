"""
List images of the former TinyMCE upload in the image library.

The admin's old editor stored uploads below ``media/tinymce/`` without a library
entry. They stay online and embedded texts keep working without this command; it
only makes them findable, reusable and protected against deletion while in use.

No file is moved, copied, changed or deleted: only database rows are added, and
running it again adds nothing twice. Without ``--apply`` it just reports.
"""
from __future__ import annotations

from pathlib import PurePosixPath

from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand
from django.db import transaction
from filer.models import Folder
from filer.models import Image as FilerImage

from studio.image_usage import authors_using
from studio.views.media import LEGACY_FOLDER, detect_extension

DIRECTORY = "tinymce"


class Command(BaseCommand):
    help = "Add library entries for images uploaded through the former TinyMCE editor."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="write the entries (default: only report)")

    def handle(self, *, apply, **options):
        if not default_storage.exists(DIRECTORY):
            self.stdout.write("There is no media/tinymce directory.")
            return
        known = set(FilerImage.objects.filter(file__startswith=f"{DIRECTORY}/").values_list("file", flat=True))
        added = skipped = 0
        for filename in sorted(default_storage.listdir(DIRECTORY)[1]):
            path = f"{DIRECTORY}/{filename}"
            if path in known:
                continue
            with default_storage.open(path) as file:
                usable = detect_extension(file) is not None
            if not usable:
                skipped += 1
                self.stdout.write(f"skipped, not a JPG, PNG or WebP image: {path}")
                continue
            added += 1
            owner = self.adopt(path, filename, apply=apply)
            self.stdout.write(f"{path}: {f'owner {owner.pk}' if owner else 'no clear owner, admins only'}")
        verb = "added" if apply else "to add (nothing written, use --apply)"
        self.stdout.write(f"{added} {verb}, {len(known)} already listed, {skipped} skipped.")

    def adopt(self, path, filename, *, apply):
        """The single author whose content uses the image is its owner."""
        image = FilerImage(
            file=path, name=PurePosixPath(filename).stem, original_filename=filename, is_public=True
        )
        authors = authors_using(image)
        image.owner = authors[0] if len(authors) == 1 else None
        if apply:
            with transaction.atomic():
                image.folder, _created = Folder.objects.get_or_create(name=LEGACY_FOLDER, parent=None)
                image.save()
        return image.owner
