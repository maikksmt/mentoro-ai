"""
List content that is in review or approved without a record of which content
that refers to. It dates from before such records existed.

Nothing is changed, here or automatically: an approval nobody can prove is not
converted into one that looks proven. Approved content must be submitted once
more before it can be published; what is online stays online meanwhile.
"""
from django.core.management.base import BaseCommand

from core.editorial_workflow import unproven_reviews
from studio.content_types import STORED_MODELS


class Command(BaseCommand):
    help = "Lists review and approved content that has to be submitted for review again. Read-only."

    def handle(self, **options):
        total = 0
        for key, model in STORED_MODELS.items():
            for obj in unproven_reviews(model):
                total += 1
                self.stdout.write(f"{key} {obj.pk}: {obj.status}, author {obj.author_id}, {obj}")
        self.stdout.write(f"{total} to be submitted again.")
