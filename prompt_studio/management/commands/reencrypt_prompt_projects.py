"""
Encrypt the projects in accounts with the newest key.

For changing ``DJANGO_PROMPT_STORAGE_KEYS`` and for checking that the configured keys open
everything, for example after a backup was restored. Without ``--apply`` nothing is written.
It can be interrupted and run again, also while the site is in use. It prints numbers, never
names, texts or keys. docs/PROMPT_STUDIO.md describes when to use it.
"""
from django.core.exceptions import ImproperlyConfigured
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from prompt_studio.encryption import Undecipherable, storage_keys
from prompt_studio.models import AccountStorage, StoredProject


class Command(BaseCommand):
    help = "Encrypt the Prompt Studio projects in accounts with the newest key."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="write the changes (default: only check and report)")

    def handle(self, *, apply, **options):
        try:
            keys = storage_keys()
        except ImproperlyConfigured as error:
            raise CommandError(str(error)) from error
        if not keys:
            raise CommandError("DJANGO_PROMPT_STORAGE_KEYS is empty. Nothing was read or changed.")

        total = older = unreadable = 0
        for pk, storage_id in StoredProject.objects.order_by("pk").values_list("pk", "storage_id").iterator():
            with transaction.atomic():
                # The lock a save takes, too: nothing newer is overwritten.
                AccountStorage.objects.select_for_update().filter(pk=storage_id).first()
                project = StoredProject.objects.filter(pk=pk).first()
                if project is None:
                    continue
                total += 1
                try:
                    changed = project.renew()
                except Undecipherable:
                    unreadable += 1
                    continue
                older += changed
                if changed and apply:
                    # Revision and date stay, so no open page is outdated by it.
                    project.save(update_fields=["summary", "content"])

        self.stdout.write(f"Projects in accounts: {total}")
        self.stdout.write(f"Already encrypted with the newest key: {total - older - unreadable}")
        self.stdout.write(f"{'Encrypted anew' if apply else 'Still encrypted with an older key'}: {older}")
        self.stdout.write(f"Not readable with any configured key: {unreadable}")
        if not apply:
            self.stdout.write("Nothing was written. Use --apply to encrypt them anew." if older else "Nothing was written.")
        if unreadable:
            raise CommandError("Some projects cannot be read. They were not changed. Do not remove any key; a key is probably missing.")
        if not older or apply:
            self.stdout.write(self.style.SUCCESS("Older keys are no longer needed for this database. Backups made before may still need them."))
