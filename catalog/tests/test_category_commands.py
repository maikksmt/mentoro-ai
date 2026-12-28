"""The two commands around categories: the clean-up list and the report."""
from io import StringIO
from unittest import mock

from django.core.cache import cache, caches
from django.core.management import call_command
from django.db import connection
from django.test import TestCase, TransactionTestCase, override_settings
from reversion.models import Version

from catalog.management.commands import trim_tool_categories
from catalog.models import Category, Tool
from core.reference_revisions import current_payload
from studio.tests.helpers import make_tool


def run(name, *args) -> str:
    out = StringIO()
    call_command(name, *args, stdout=out)
    return out.getvalue()


class TrimToolCategoriesTests(TestCase):
    def setUp(self):
        self.categories = {}
        for slug in ("breit", "genau", "neu"):
            category = Category.objects.create()
            category.create_translation("de", name=slug.title(), slug=slug)
            self.categories[slug] = category
        self.tool, self.only_broad = make_tool("One"), make_tool("Two")
        self.assign(self.tool, "breit", "genau", "neu")
        self.assign(self.only_broad, "breit")
        entries = [(self.tool.slug, {"breit"}), (self.only_broad.slug, {"breit"}), ("gone", {"breit"})]
        patcher = mock.patch.object(trim_tool_categories, "read_list", return_value=entries)
        patcher.start()
        self.addCleanup(patcher.stop)

    def assign(self, tool, *slugs):
        tool.categories.set([self.categories[slug] for slug in slugs])

    def of(self, tool) -> set[str]:
        return {category.translations.get().slug for category in tool.categories.all()}

    def test_without_apply_nothing_is_written(self):
        out = run("trim_tool_categories")
        self.assertIn(f"leaves  {self.tool.slug}: breit", out)
        self.assertIn("nothing written", out)
        self.assertEqual(self.of(self.tool), {"breit", "genau", "neu"})
        self.assertFalse(Version.objects.exists())

    def test_apply_keeps_the_rest_and_leaves_no_tool_without_a_category(self):
        out = run("trim_tool_categories", "--apply")
        self.assertEqual(self.of(self.tool), {"genau", "neu"})
        self.assertEqual(self.of(self.only_broad), {"breit"})
        self.assertIn("1 tools changed, 0 as intended, 2 left out", out)
        self.assertEqual(Category.objects.count(), 3)
        self.assertIn("0 tools changed, 1 as intended", run("trim_tool_categories", "--apply"))

    def test_history_has_the_state_before_and_undo_brings_it_back(self):
        before = current_payload(self.tool)
        run("trim_tool_categories", "--apply")
        self.assertEqual(Version.objects.get_for_object(self.tool).count(), 2)
        run("trim_tool_categories", "--undo", "--apply")
        self.assertEqual(current_payload(Tool.objects.get(pk=self.tool.pk)), before)


class TrimListTests(TestCase):
    def test_the_list_is_complete_and_unambiguous(self):
        with trim_tool_categories.LIST.open(encoding="utf-8", newline="") as file:
            rows = list(trim_tool_categories.csv.DictReader(file))
        self.assertEqual(len({row["tool"] for row in rows}), len(rows))
        for row in rows:
            with self.subTest(tool=row["tool"]):
                stays, leaves = set(row["stays"].split()), set(row["leaves"].split())
                self.assertTrue(1 <= len(stays) <= 3 and leaves and not stays & leaves)


class ReportTests(TransactionTestCase):
    def test_the_report_counts_without_writing(self):
        tool = make_tool("Public")
        category = Category.objects.create()
        category.create_translation("en", name="Images", slug="images")
        tool.categories.add(category)
        with mock.patch.object(Tool, "save", side_effect=AssertionError):
            out = run("content_structure_report")
        self.assertIn("Images: 1, 0", out)
        self.assertIn("without a name in: de", out)
        self.assertIn("can be used for free: 0", out)

    def test_a_full_cache_table_does_not_stop_the_report(self):
        """The cache lives in the database. Cleaning it up is a write and used to end the report."""
        category = Category.objects.create()
        category.set_current_language("en")
        category.name = "Images"
        category.save()
        full = {
            "default": {
                "BACKEND": "django.core.cache.backends.db.DatabaseCache",
                "LOCATION": "report_test_cache",
                "OPTIONS": {"MAX_ENTRIES": 1},
            }
        }
        with override_settings(CACHES=full):
            call_command("createcachetable", verbosity=0)
            self.addCleanup(self.drop_cache_table)
            for number in range(3):
                cache.set(f"entry-{number}", number)
            before = caches["default"]
            self.assertIn("Images: 0, 0", run("content_structure_report"))
            self.assertIs(caches["default"], before)

    def drop_cache_table(self):
        with connection.cursor() as cursor:
            cursor.execute("DROP TABLE report_test_cache")
