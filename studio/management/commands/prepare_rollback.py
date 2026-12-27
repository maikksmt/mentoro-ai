"""
Prepare the data for running a release from before the Studio again.

Those releases read tools, tags, categories, guide sections and the starter
setting of a page from the current rows. Since the Studio those rows may hold a
draft, which would become public with the rollback, and a language missing in
the draft would go offline. This command puts the published content back into
the current rows wherever they differ. Each draft is saved in the version
history first and can be restored from there.

Run it with the new release, right before switching to the old one, while
nobody is editing. Without ``--apply`` it only lists what would change.
"""
from django.core.management.base import BaseCommand
from django.db import transaction

from core.editorial_revisions import (
    draft_differs_from_published,
    reset_draft_to_published,
)
from studio.content_types import CONTENT_TYPES


class Command(BaseCommand):
    help = "Replaces drafts of published content by the published version before a rollback."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="change the data (default: only list)")

    @transaction.atomic
    def handle(self, *, apply, **options):
        total = 0
        for spec in CONTENT_TYPES:
            for obj in spec.model._default_manager.visible_on_site().order_by("pk"):
                if not obj.live_i18n or not draft_differs_from_published(obj):
                    continue
                total += 1
                self.stdout.write(f"{spec.key} {obj.pk}: {obj.status}, author {obj.author_id}")
                if apply:
                    reset_draft_to_published(obj)
            if apply:
                # The old release does not update this snapshot. Left in place it
                # would be outdated when the new release comes back; without it,
                # the current rows count, which now are the published ones.
                spec.model._default_manager.order_by().update(live_structure=None)
        self.stdout.write(f"{total} {'reset' if apply else 'to reset (nothing changed, use --apply)'}.")
