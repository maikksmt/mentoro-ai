from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.management import CommandError, call_command
from django.test import TestCase

User = get_user_model()


class AuditAdminAccessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        def person(name, *groups, **extra):
            user = User.objects.create_user(name, password="pw", **extra)
            user.groups.set([Group.objects.get_or_create(name=group)[0] for group in groups])
            return user

        cls.author = person("staff-author", "Author", is_staff=True)
        cls.editor = person("staff-editor", "Editor", is_staff=True)
        cls.plain = person("plain-author", "Author")
        cls.admin = person("business-admin", "Editor", "Admin", is_staff=True)
        cls.technician = person("technician", "Author", is_staff=True)
        cls.technician.user_permissions.add(Permission.objects.get(codename="view_user"))
        cls.root = person("root", "Author", is_staff=True, is_superuser=True)

    def run_command(self, *args):
        out = StringIO()
        call_command("audit_admin_access", *args, stdout=out)
        return out.getvalue()

    def staff(self):
        return set(User.objects.filter(is_staff=True).values_list("username", flat=True))

    def test_lists_only_purely_editorial_accounts_and_changes_nothing(self):
        before = self.staff()
        output = self.run_command()
        self.assertIn("staff-author", output)
        self.assertIn("staff-editor", output)
        for name in ("plain-author", "business-admin", "technician", "root"):
            self.assertNotIn(name, output)
        self.assertEqual(self.staff(), before)

    def test_revokes_only_the_named_account(self):
        before = self.staff()
        self.run_command("--revoke", str(self.author.pk))
        self.assertEqual(self.staff(), before - {"staff-author"})

    def test_an_account_outside_the_list_stops_the_whole_run(self):
        before = self.staff()
        with self.assertRaises(CommandError):
            self.run_command("--revoke", str(self.author.pk), str(self.root.pk))
        self.assertEqual(self.staff(), before)
