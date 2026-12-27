"""
List accounts that still carry ``is_staff`` although their only role is Author
or Editor.

The Django Admin already turns them away (``mentoroai.admin_site``), so nothing
has to happen for the system to be safe. The command helps to tidy up those
accounts deliberately, one by one. Without ``--revoke`` it only reads.
"""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.authz import admin_group_names, author_group_names, editor_group_names


def editorial_staff():
    """Staff accounts without superuser status, admin group or any permission
    beyond what their editorial groups give them."""
    editorial = {*author_group_names(), *editor_group_names()}
    users = (
        get_user_model()
        .objects.filter(is_staff=True, is_superuser=False, groups__name__in=editorial)
        .exclude(groups__name__in=admin_group_names())
        .distinct()
        .order_by("pk")
    )
    for user in users:
        groups = set(user.groups.values_list("name", flat=True))
        if groups <= editorial and not user.user_permissions.exists():
            yield user, sorted(groups)


class Command(BaseCommand):
    help = "Lists authors and editors who still have staff status. Changes nothing without --revoke."

    def add_arguments(self, parser):
        parser.add_argument(
            "--revoke",
            nargs="+",
            type=int,
            metavar="USER_ID",
            help="Remove the staff status of exactly these listed accounts.",
        )

    def handle(self, *args, revoke=None, **options):
        found = {user.pk: (user, groups) for user, groups in editorial_staff()}
        if revoke:
            unknown = sorted(set(revoke) - found.keys())
            if unknown:
                raise CommandError(
                    "Nothing was changed. Not in the list: " + ", ".join(map(str, unknown))
                )
            with transaction.atomic():
                for pk in dict.fromkeys(revoke):
                    user, _groups = found[pk]
                    user.is_staff = False
                    user.save(update_fields=["is_staff"])
                    self.stdout.write(f"{pk}\t{user.get_username()}\tstaff status removed")
            return
        if not found:
            self.stdout.write("No author or editor account has staff status.")
            return
        for pk, (user, groups) in found.items():
            state = "active" if user.is_active else "inactive"
            self.stdout.write(f"{pk}\t{user.get_username()}\t{', '.join(groups)}\t{state}")
