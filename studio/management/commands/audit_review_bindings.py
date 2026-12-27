"""
List content that is in review or approved without a record of which content
that refers to. It dates from before such records existed.

Nothing is changed, here or automatically: an approval nobody can prove is not
converted into one that looks proven. Approved content must be submitted once
more before it can be published; what is online stays online meanwhile.
"""
from django.core.management.base import BaseCommand

from core.editorial_workflow import unproven_reviews
from studio.content_types import CONTENT_TYPES


class Command(BaseCommand):
    help = "Lists review and approved content that has to be submitted for review again. Read-only."

    def handle(self, **options):
        total = 0
        for spec in CONTENT_TYPES:
            for obj in unproven_reviews(spec.model):
                total += 1
                self.stdout.write(f"{spec.key} {obj.pk}: {obj.status}, author {obj.author_id}, {obj}")
        self.stdout.write(f"{total} to be submitted again.")
