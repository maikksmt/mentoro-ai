from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import translation

from glossary.management.commands.link_glossary_terms import read_pairs
from glossary.models import GlossaryTerm


class LinkGlossaryTermsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.pairs = read_pairs()
        GlossaryTerm.objects.bulk_create(
            GlossaryTerm(term=slug, slug=slug, language=language, short_definition="x", category="y")
            for pair in cls.pairs for language, slug in zip(("de", "en"), pair, strict=True)
        )

    def run_it(self, *args) -> str:
        out = StringIO()
        call_command("link_glossary_terms", *args, stdout=out)
        return out.getvalue()

    def rows(self) -> list[dict]:
        return list(GlossaryTerm.objects.order_by("pk").values())

    def term(self, language, slug):
        return GlossaryTerm.objects.get(language=language, slug=slug)

    def linked(self) -> int:
        return sum(
            self.term("de", de).translation_group == self.term("en", en).translation_group for de, en in self.pairs
        )

    def test_the_list_names_every_term_once(self):
        self.assertEqual(len(self.pairs), 131)
        for side in zip(*self.pairs, strict=True):
            self.assertEqual(len(set(side)), 131)

    def test_without_apply_nothing_is_written(self):
        before = self.rows()
        for args in ((), ("--undo",)):
            self.run_it(*args)
            self.assertEqual(self.rows(), before)
        self.assertIn("131 to be linked (nothing written, use --apply), 0 already linked, 0 left out", self.run_it())

    def test_only_the_link_of_the_english_term_changes(self):
        before = self.rows()
        self.assertIn("131 linked, 0 already linked, 0 left out", self.run_it("--apply"))
        self.assertEqual(self.linked(), 131)
        for old, new in zip(before, self.rows(), strict=True):
            changed = {name for name in old if old[name] != new[name]}
            self.assertEqual(changed, {"translation_group"} if old["language"] == "en" else set())

    def test_again_changes_nothing_and_undo_separates(self):
        self.run_it("--apply")
        linked = self.rows()
        self.assertIn("0 linked, 131 already linked", self.run_it("--apply"))
        self.assertEqual(self.rows(), linked)
        self.assertIn("131 separated", self.run_it("--undo", "--apply"))
        self.assertEqual(self.linked(), 0)
        self.assertEqual(GlossaryTerm.objects.values("translation_group").distinct().count(), 262)

    def test_a_missing_or_otherwise_linked_term_is_left_out(self):
        (missing, _), (de, en) = self.pairs[:2]
        self.term("de", missing).delete()
        other = GlossaryTerm.objects.create(
            term="Other", slug="other", language="de", short_definition="x",
            translation_group=self.term("en", en).translation_group,
        )
        report = self.run_it("--apply")
        self.assertIn(f"not found: de/{missing}", report)
        self.assertIn(f"de/{de} - en/{en}: already linked to another term", report)
        self.assertIn("129 linked, 0 already linked, 2 left out", report)
        self.assertEqual(self.term("en", en).translation_group, other.translation_group)

    def test_linked_pages_name_each_other(self):
        de, en = next(pair for pair in self.pairs if pair[0] != pair[1])
        with translation.override("de"):
            page = reverse("glossary:detail", kwargs={"slug": de})
        self.assertNotContains(self.client.get(page), f"/en/glossary/{en}/")
        self.run_it("--apply")
        self.assertContains(self.client.get(page), f"/en/glossary/{en}/")
