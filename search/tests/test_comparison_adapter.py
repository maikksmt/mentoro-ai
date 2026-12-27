"""
Beta 10.5: what is specific to the comparison adapter.

The compared tools are searchable by name and by what is said about them. This
module also
confirms the adapter is independent of the public comparison list search
hardened in Beta 10.2.

Beta 11.9 moved the visibility rule: comparisons no longer expose strictly
published objects only - a comparison mid-review keeps its published values
searchable, like every other editorial model.
"""
from datetime import timedelta
from unittest import skipUnless

from django.db import connection
from django.test import RequestFactory, TestCase
from django.utils import timezone, translation

from catalog.models import Tool
from compare.models import Comparison, ComparisonToolEntry
from compare.views import ComparisonListView
from search.adapters.comparisons import (
    COMPARISON_SEARCH_FIELDS,
    ComparisonSearchAdapter,
)
from search.query import normalize_search_query
from search.result_types import SearchResultKind
from search.tests.editorial_fixtures import (
    ADAPTER_SPECS,
    begin_unpublished_revision,
    make_author,
    publish,
)

postgresql_only = skipUnless(
    connection.vendor == "postgresql", "PostgreSQL full-text search required"
)

COMPARISON_SPEC = next(spec for spec in ADAPTER_SPECS if spec.name == "comparison")


class ComparisonAdapterTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.author = make_author("comparison-adapter-editor")

    def setUp(self):
        self.adapter = ComparisonSearchAdapter()

    def search(self, term, language_code="en"):
        return self.adapter.search(
            query=normalize_search_query(term), language_code=language_code
        )

    def ids(self, term, language_code="en"):
        return [r.object_id for r in self.search(term, language_code)]

    def make(self, slug, **values):
        payload = {
            "title": "Neutral comparison heading",
            "intro": "neutral intro",
            "body": "neutral body",
            "slug": slug,
        }
        payload.update(values)
        return publish(COMPARISON_SPEC, author=self.author, translations={"en": payload})


class ComparisonFieldConfigurationTests(TestCase):
    def test_indexes_its_texts_and_the_compared_tools(self):
        self.assertEqual(
            [f.public_field for f in COMPARISON_SEARCH_FIELDS],
            ["title", "intro", "body", "tools", "entries"],
        )

    def test_no_outro_field_exists_on_the_model(self):
        self.assertNotIn(
            "outro",
            [f.name for f in Comparison._parler_meta.root_model._meta.get_fields()],
        )

    def test_adapter_kind(self):
        self.assertIs(ComparisonSearchAdapter.kind, SearchResultKind.COMPARISON)


@postgresql_only
class ComparisonToolMetadataTests(ComparisonAdapterTestCase):
    """
    Names and texts of the compared tools: the published ones, and only of
    tools that are public.
    """

    def _with_tool(self, slug, tool_names, **entry_text):
        comparison = self.make(slug)
        tool = Tool.objects.create(slug=f"{slug}-tool", published_at=timezone.now())
        for language_code, name in tool_names.items():
            tool.create_translation(
                language_code, name=name, short_description="", long_description=""
            )
        entry = ComparisonToolEntry.objects.create(comparison=comparison, tool=tool)
        entry.create_translation("en", **entry_text)
        return comparison, tool

    def _publish_entries(self, comparison):
        comparison.live_entries = comparison.build_live_entries()
        comparison.save()

    def test_names_and_texts_are_found_once_published(self):
        comparison, _ = self._with_tool(
            "cmp-tool-en", {"en": "Tooltoken Studio"}, pros="<ul><li>Prostoken</li></ul>"
        )
        self.assertNotIn(comparison.pk, self.ids("Tooltoken"))
        self.assertNotIn(comparison.pk, self.ids("Prostoken"))

        self._publish_entries(comparison)
        self.assertIn(comparison.pk, self.ids("Tooltoken"))
        result = next(r for r in self.search("Prostoken") if r.object_id == comparison.pk)
        self.assertEqual(result.summary, "Prostoken")

    def test_a_tool_that_is_not_public_contributes_nothing(self):
        comparison, tool = self._with_tool(
            "cmp-hidden-en", {"en": "Hiddentoken"}, summary="Secrettoken"
        )
        self._publish_entries(comparison)
        Tool.objects.filter(pk=tool.pk).update(
            published_at=timezone.now() + timedelta(days=9)
        )
        self.assertNotIn(comparison.pk, self.ids("Hiddentoken"))
        self.assertNotIn(comparison.pk, self.ids("Secrettoken"))

    def test_a_name_in_another_language_is_not_found(self):
        comparison, _ = self._with_tool("cmp-foreign-en", {"de": "Fremdtoken"})
        self._publish_entries(comparison)
        self.assertNotIn(comparison.pk, self.ids("Fremdtoken"))

    def test_content_from_before_the_entry_snapshot_uses_its_current_entries(self):
        comparison, _ = self._with_tool(
            "cmp-older-en", {"en": "Oldertoken"}, summary="Oldtexttoken"
        )
        Comparison.objects.filter(pk=comparison.pk).update(live_entries=None)
        self.assertIn(comparison.pk, self.ids("Oldertoken"))
        self.assertIn(comparison.pk, self.ids("Oldtexttoken"))

    def test_comparison_with_tools_is_still_findable_by_its_own_text(self):
        comparison, _ = self._with_tool(
            "cmp-tool-own-en", {"en": "Some Tool"}
        )
        self.assertIn(comparison.pk, self.ids("Neutral"))

    def test_tools_do_not_duplicate_results(self):
        comparison = self.make("cmp-multitool-en", title="Multitooltoken comparison")
        for index in range(3):
            tool = Tool.objects.create(slug=f"cmp-multitool-{index}")
            tool.create_translation(
                "en", name=f"Tool {index}", short_description="", long_description=""
            )
            ComparisonToolEntry.objects.create(comparison=comparison, tool=tool)
        self.assertEqual(self.ids("Multitooltoken").count(comparison.pk), 1)


@postgresql_only
class ComparisonVisibilityTests(ComparisonAdapterTestCase):
    def test_review_with_live_revision_stays_searchable_under_published_values(self):
        # Beta 11.9: visible_in_language() uses visible_on_site(), so - like
        # a guide - the comparison keeps its public presence during review.
        # Search follows the model, and keeps matching the *published* text.
        comparison = self.make("cmp-review-en", title="Reviewtoken comparison")
        self.assertIn(comparison.pk, self.ids("Reviewtoken"))

        begin_unpublished_revision(
            comparison, author=self.author, language_code="en", intro="edited"
        )
        self.assertIn(comparison.pk, self.ids("Reviewtoken"))
        self.assertIn(
            comparison.pk,
            list(
                Comparison.objects.visible_in_language("en").values_list("pk", flat=True)
            ),
        )

    def test_review_edit_text_is_not_searchable_before_republishing(self):
        comparison = self.make("cmp-review-draft-en", title="Reviewdraft comparison")
        begin_unpublished_revision(
            comparison, author=self.author, language_code="en", intro="Draftneedle intro"
        )
        self.assertNotIn(comparison.pk, self.ids("Draftneedle"))

    def test_search_matches_the_public_queryset(self):
        self.make("cmp-parity-a-en", title="Paritytoken one")
        self.make("cmp-parity-b-en", title="Paritytoken two")
        public_ids = set(
            Comparison.objects.visible_in_language("en").values_list("pk", flat=True)
        )
        self.assertTrue(set(self.ids("Paritytoken")).issubset(public_ids))


@postgresql_only
class ComparisonListSearchUnaffectedTests(ComparisonAdapterTestCase):
    """The Beta 10.2 list search and this adapter are independent."""

    def _list_queryset_ids(self, term, language_code):
        with translation.override(language_code):
            request = RequestFactory().get(f"/{language_code}/compare/", {"q": term})
            view = ComparisonListView()
            view.request = request
            return [obj.pk for obj in view.get_queryset()]

    def test_list_search_still_matches_its_own_language_only(self):
        comparison = publish(
            COMPARISON_SPEC,
            author=self.author,
            translations={
                "en": {
                    "title": "Listtoken comparison",
                    "intro": "i",
                    "body": "b",
                    "slug": "cmp-list-en",
                },
                "de": {
                    "title": "Deutscher Vergleich",
                    "intro": "i",
                    "body": "b",
                    "slug": "cmp-list-de",
                },
            },
        )
        self.assertIn(comparison.pk, self._list_queryset_ids("Listtoken", "en"))
        self.assertNotIn(comparison.pk, self._list_queryset_ids("Listtoken", "de"))

    def test_list_search_uses_substring_while_the_adapter_uses_full_text(self):
        # The list search matches any part of a text, the adapter only the
        # beginning of a word there. Both are correct for their surface - this
        # pins that the adapter did not change the list's behaviour.
        comparison = self.make("cmp-substring-en", intro="A substringtoken intro")
        self.assertIn(comparison.pk, self._list_queryset_ids("ubstringtok", "en"))
        self.assertNotIn(comparison.pk, self.ids("ubstringtok"))
