"""
Make the smaller copies of images uploaded before there were any.

New uploads get theirs at once (core/image_variants.py). Originals and texts are not changed, and
running it again makes nothing twice. Without ``--apply`` it only counts.
"""
from django.core.management.base import BaseCommand
from filer.models import Image as FilerImage

from core.image_variants import build_quietly, picture


class Command(BaseCommand):
    help = "Make the smaller copies of older images in the library."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="write the copies (default: only report)")

    def handle(self, *, apply, **options):
        without = built = written = 0
        # One after the other, so that a small server only ever holds one image.
        for name in FilerImage.objects.filter(is_public=True).order_by("pk").values_list("file", flat=True).iterator():
            found = picture(name) if name else None
            if found is None or found.copies:
                continue
            without += 1
            if apply and (size := build_quietly(name)):
                built += 1
                written += size
        if apply:
            self.stdout.write(f"{built} of {without} images without copies got some, {written // 1024} KB.")
        else:
            self.stdout.write(f"{without} images without copies (nothing written, use --apply).")
