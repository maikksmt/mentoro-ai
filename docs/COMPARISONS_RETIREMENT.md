# Comparisons: retired

The product decision in issue #227: MentoroAI no longer offers comparisons. The
Prompt Studio took their place in the menu. This page says what happens now,
what is still stored, and what a later clean-up would involve.

## What visitors and authors see

| Where | Now |
|---|---|
| `/de/compare/`, `/en/compare/` and every address below | HTTP 410 with a page that leads to the tools and the Prompt Studio |
| Menu, footer, home page, "What to find", roadmap | no comparisons |
| Search, sitemaps, counters, teasers, related content | no comparisons; the cache of the counters has a new version, so nothing old is served |
| Links in guides that point to a comparison | not shown; the entry stays stored |
| Studio: overview, lists, forms, review, preview, notices | no comparisons |
| Direct calls that create, edit, submit, approve, publish or restore one | refused for every role (`core/retired.py`) |

410 instead of a redirect: no page took over what a comparison offered, and a
redirect to something else is treated by search engines like a missing page.

Texts that link to `/compare/` in their body are not changed automatically.
`comparison_archive` lists them. In the 42 guides, use cases and prompts that
were public on 27 December 2026 there was none.

## What stays

Nothing was deleted, and no migration was added or removed.

- the tables of `compare` with all texts, entries and published snapshots
- version history and review records; the rights themselves stay defined, but
  authors and editors no longer have them
- images: one that only a stored comparison uses still counts as used
- the guard that keeps a tool from being deleted while a stored comparison
  contains it
- the models, because migrations, history and the export need them

```bash
python manage.py comparison_archive                        # what there is
python manage.py comparison_archive --output archive.json  # everything, as a file

python manage.py comparison_archive --compare archive.json # fails if anything differs from the file
```

All of them only read. The release before this one does not have the command, but
its file runs there, too: [RELEASE_PROMPT_STUDIO.md](RELEASE_PROMPT_STUDIO.md) is
the procedure for the server, from the inventory before the release to going back.
On 27 December 2026 one comparison was public per language; drafts and versions
can only be counted on the server.

**Going back** is a revert of the commits. No data has to be restored.

## Clean-up: only after an explicit decision

Not part of this change and not carried out. It would remove data for good.

1. Decide whether texts are to be reused, for example in a guide.
2. `comparison_archive --output …`, a database backup, and a test that both can
   be read back.
3. Remove or change the links the command lists.
4. Check the images it lists: delete only those no other content uses
   (`studio/image_usage.py` answers that).
5. A release that removes reviews, versions and guide entries of comparisons,
   then the tables, in a migration of its own. `compare/migrations` stays until
   then; migrations of other apps refer to it.
6. Remove `core/retired.py`, the deletion guard for comparisons and the branches
   for comparisons in `core/live_structure.py`, `core/editorial_*.py` and
   `studio/content_types.py`.
7. Keep the 410 answer for at least a year.

## Tests

406 tests were removed or renamed because what they checked no longer exists.
None was removed for another reason. No setting, threshold or check of the CI
was relaxed. Successors are in `compare/tests/test_retirement.py` unless named.

| Test file before | Classes | Tests | What replaces it |
|---|---|---:|---|
| `catalog/tests/test_filters_and_pagination.py` | ComparisonListPaginationRegressionTests | 2 | List gone; the same rule for tools stays in the file |
| `compare/tests/test_body_sanitization.py` | ComparisonBodySanitizationTests | 2 | Public page: gone, answers 410. `test_retirement.PublicTests` |
| `compare/tests/test_draft_preview_cache_isolation.py` | PreviewCacheIsolationTests, PreviewDataIntegrityTests | 11 | Draft preview of comparisons: closed with the type. The preview of the other types: `guides`, `prompts`, `usecases` `/tests/test_draft_preview_*` |
| `compare/tests/test_draft_preview_entries.py` | EntryDeletedToolTests, EntryDraftValueTests, EntryLanguageSafetyTests, FutureToolInPreviewTests, SnapshotMembershipInPreviewTests, ToolNameLanguageFallbackTests | 16 | Draft preview of comparisons: closed with the type. The preview of the other types: `guides`, `prompts`, `usecases` `/tests/test_draft_preview_*` |
| `compare/tests/test_draft_preview_language.py` | PreviewLanguageIsolationTests | 8 | Draft preview of comparisons: closed with the type. The preview of the other types: `guides`, `prompts`, `usecases` `/tests/test_draft_preview_*` |
| `compare/tests/test_draft_preview_permissions.py` | DraftPreviewPermissionTests | 9 | Draft preview of comparisons: closed with the type. The preview of the other types: `guides`, `prompts`, `usecases` `/tests/test_draft_preview_*` |
| `compare/tests/test_draft_preview_queries.py` | DataIntegrityTests, FullPreviewRequestQueryTests, HelperMixedEntriesQueryTests, HelperScalingQueryTests, HelperSingleEntryQueryTests, TemplateRenderQueryTests | 23 | Draft preview of comparisons: closed with the type. The preview of the other types: `guides`, `prompts`, `usecases` `/tests/test_draft_preview_*` |
| `compare/tests/test_draft_preview_related_content.py` | RelatedContentInThePreviewTests | 6 | Draft preview of comparisons: closed with the type. The preview of the other types: `guides`, `prompts`, `usecases` `/tests/test_draft_preview_*` |
| `compare/tests/test_draft_preview_rendering.py` | DraftVersusLiveTests, TemplateParityTests, WorkflowStatusTests | 16 | Draft preview of comparisons: closed with the type. The preview of the other types: `guides`, `prompts`, `usecases` `/tests/test_draft_preview_*` |
| `compare/tests/test_draft_preview_route.py` | DraftPreviewRouteTests | 15 | Draft preview of comparisons: closed with the type. The preview of the other types: `guides`, `prompts`, `usecases` `/tests/test_draft_preview_*` |
| `compare/tests/test_live_card_tools.py` | DataIntegrityTests, DraftDeletionCardTests, DraftReorderCardTests, DraftToolSwapCardTests, LanguageCardTests, LiveBadgeTests, NewDraftEntryCardTests, PaginationCardTests, QueryCountTests, SnapshotMembershipCardTests, StateCCardTests, SurfaceConsistencyTests, ToolVisibilityCardTests | 29 | Public page, cards and filters read from the published snapshot: gone. That the snapshot itself stays stored: `test_retirement.PreservationTests` |
| `compare/tests/test_live_category_filters.py` | DataIntegrityTests, DeduplicationAndSortingTests, DraftDeletionCategoryTests, DraftReorderCategoryTests, DraftToolSwapCategoryTests, GlobalToolVisibilityCategoryTests, InvalidCategoryFilterTests, LanguageIsolationCategoryTests, NewDraftEntryCategoryTests, QueryCountTests, SnapshotMembershipCategoryTests, StateCLegacyCategoryTests | 32 | Public page, cards and filters read from the published snapshot: gone. That the snapshot itself stays stored: `test_retirement.PreservationTests` |
| `compare/tests/test_live_entries.py` | DeletedToolTests, EntryContentTests, EntryStructureTests, LegacyEntryRenderingTests | 19 | Public page, cards and filters read from the published snapshot: gone. That the snapshot itself stays stored: `test_retirement.PreservationTests` |
| `compare/tests/test_live_entries_language.py` | EntryLanguageIsolationTests | 9 | Public page, cards and filters read from the published snapshot: gone. That the snapshot itself stays stored: `test_retirement.PreservationTests` |
| `compare/tests/test_live_entry_membership.py` | AlreadySnapshottedToolBecomesPublicTests, DataIntegrityTests, DraftDeletionTests, DraftReorderTests, DraftToolSwapTests, NewDraftEntryTests, ReworkNewEntryTests | 24 | Public page, cards and filters read from the published snapshot: gone. That the snapshot itself stays stored: `test_retirement.PreservationTests` |
| `compare/tests/test_live_entry_tool_visibility.py` | AllToolsNonPublicTests, DataIntegrityTests, FutureToolTests, LanguageNeutralToolFilterTests, LinkSecurityTests, MixedSnapshotOrderTests, PublicToolEntryTests, QueryCountTests, ToolBecomesNonPublicTests, ToolBecomesPublicTests | 18 | Public page, cards and filters read from the published snapshot: gone. That the snapshot itself stays stored: `test_retirement.PreservationTests` |
| `compare/tests/test_live_snapshot_surfaces.py` | ArchivedComparisonLeavesPublicSurfacesTests, CacheAndDataIntegrityTests, NeverPublishedComparisonIsInvisibleEverywhereTests, PublicSurfacesDuringReviewTests | 17 | Public page, cards and filters read from the published snapshot: gone. That the snapshot itself stays stored: `test_retirement.PreservationTests` |
| `compare/tests/test_live_visibility.py` | ParentDraftVersusLiveTests | 8 | Public page, cards and filters read from the published snapshot: gone. That the snapshot itself stays stored: `test_retirement.PreservationTests` |
| `compare/tests/test_published_edit_visibility.py` | ComparisonPublishedEditStaysOnlineTests | 1 | Public page: gone, answers 410. `test_retirement.PublicTests` |
| `compare/tests/test_related_comparisons_language_safety.py` | RelatedComparisonsBilingualTests, RelatedComparisonsLanguageLeakReproductionTests, RelatedComparisonsLanguageStateTests, RelatedComparisonsRankingAndLimitTests, RelatedComparisonsStatusAndExclusionTests | 14 | Related comparisons: gone. `compare/tests/test_retirement.py` |
| `compare/tests/test_related_comparisons_live_tools.py` | CandidateDraftDeletionTests, CandidateDraftToolSwapTests, DataIntegrityTests, GlobalToolStatusTests, LanguageTests, NewCandidateDraftEntryTests, QueryCountTests, RankingFactorsUnchangedTests, SnapshotMembershipTests, SourceDraftToolSwapTests, SourceNewDraftEntryTests, StateCTests, SurfaceIntegrationTests | 33 | Related comparisons: gone. `compare/tests/test_retirement.py` |
| `compare/tests/test_search_language_safety.py` | ComparisonSearchCategoryCombinationTests, ComparisonSearchDuplicateTests, ComparisonSearchPaginationTests, ComparisonSearchTitleLanguageIsolationTests, ComparisonSearchToolNameLanguageIsolationTests, ComparisonSearchTranslatedFieldsLanguageIsolationTests, ComparisonSearchVisibilityUnchangedTests | 26 | Search field of the comparison list: gone. Old addresses with a query: `test_retirement.PublicTests` |
| `compare/tests/test_templates.py` | ComparisonDetailReadingAxisTests | 2 | Public page: gone, answers 410. `test_retirement.PublicTests` |
| `compare/tests/test_templatetags_get_item.py` | GetItemTemplateTagTests | 2 | Public page: gone, answers 410. `test_retirement.PublicTests` |
| `compare/tests/test_url_language_safety.py` | ComparisonDetailResolverLiveSnapshotPriorityTests, ComparisonGetAbsoluteUrlLanguageSafetyTests | 4 | Public page: gone, answers 410. `test_retirement.PublicTests` |
| `compare/tests/test_urls.py` | CompareURLTests | 2 | Public page: gone, answers 410. `test_retirement.PublicTests` |
| `compare/tests/test_views_public.py` | ComparisonDetailLanguageTests, ComparisonInventoryConsistencyTests, ComparisonListLanguageIsolationTests | 15 | Public page: gone, answers 410. `test_retirement.PublicTests` |
| `content/tests/test_editorial_cards.py` | EditorialCardStructureTests | 1 | Card gone |
| `content/tests/test_footer.py` | FooterExploreGroupTests | 1 | Now `test_all_explore_links_present_with_correct_language_urls`: one entry "Prompt Studio" instead of prompts and comparisons. `test_the_prompt_studio_is_the_only_way_to_the_prompts` checks footer, home page, "What to find" and the search |
| `content/tests/test_global_search_entry.py` | ActiveStateTests | none, changed | `test_search_page_does_not_activate_another_section` looks at the menu entry "Prompt Studio" instead of the link to the templates |
| `content/tests/test_home_priority.py` | HomeEmptyAreaTests, HomeInventoryStillDynamicTests | 2 | Inventory without comparisons; the generic rule is `test_recession_is_generic_not_hardcoded` |
| `content/tests/test_latest_content.py` | LatestContentComparisonLanguageTests, LatestContentMixAndLimitPreservedTests | 4 | Teasers without comparisons; now `test_all_types_can_still_appear_together` |
| `content/tests/test_latest_content_truncation.py` | LatestContentTruncationTests | 1 | Teaser gone; the other types stay |
| `content/tests/test_navigation.py` | ActiveNavSectionTests | 2 | Menu item gone; `test_retirement.PublicTests` |
| `content/tests/test_templatetags.py` | TestTemplateTagGetItem | 1 | The template filter `get_item` had no other user and was removed |
| `core/tests/test_context_processors.py` | NavActiveSectionContextProcessorTests | 2 | Menu item gone; prompts now mark "Prompt Studio": `test_prompts_list_and_detail_mark_the_prompt_studio` |
| `core/tests/test_i18n_next.py` | I18nNextMissingTranslationDoesNotCrashTests | 1 | Page gone; the same rule for the other types stays in the file |
| `core/tests/test_public_inventory.py` | EditorialCountTests | 1 | Counter gone |
| `core/tests/test_public_inventory_cache.py` | PublicInventoryCacheVersionBumpTests | 2 | Same tests for the new cache version 7 |
| `core/tests/test_public_teaser.py` | ComparisonTeaserLiveRevisionTests | 3 | Teaser gone; the other types stay |
| `prompts/tests/test_public_author_snapshot.py` | OtherEditorialTypesUnaffectedTests | 1 | Card gone |
| `search/tests/test_comparison_adapter.py` | ComparisonFieldConfigurationTests, ComparisonListSearchUnaffectedTests, ComparisonToolMetadataTests, ComparisonVisibilityTests | 14 | Adapter removed. No hit for a comparison: `test_retirement.PublicTests` |
| `search/tests/test_registry.py` | RegistryTests | 1 | Now four adapters: `test_holds_exactly_four_adapters` |
| `search/tests/test_result_types.py` | SearchResultKindTests | 1 | Now four types: `test_covers_exactly_the_four_searchable_types` |
| `search/tests/test_search_page_integration.py` | MixedResultsTests | 1 | Now `test_all_four_content_types_appear` |
| `studio/tests/test_contracts.py` | DeletedToolTests | 1 | A deleted tool on a public comparison: page gone. Deletion guard for tools in stored comparisons stays: `test_reference.ToolTests` |
| `studio/tests/test_editing.py` | ComparisonRowTests | 3 | Form gone; opening and saving is refused: `test_retirement.WritingTests` |

Kept and still run: the tests for the models, permissions, review records,
history and language fallback of stored comparisons in `compare/tests/`.
