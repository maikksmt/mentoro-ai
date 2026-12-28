"""
Publish approved content whose planned date has come.

Meant to run every minute on the server, see docs/STUDIO.md. Running it twice at
the same time or later than planned does no harm.
"""
from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError

from core.editorial_schedule import publish_due


class Command(BaseCommand):
    help = "Publishes approved guides, prompts and practical examples whose planned date has come."

    def handle(self, **options):
        outcome = publish_due()
        for label in outcome.published:
            self.stdout.write(f"published: {label}")
        for label in outcome.refused:
            self.stdout.write(f"not published: {label}")
        if outcome.failed:
            raise CommandError(f"failed, will be tried again: {', '.join(outcome.failed)}")
