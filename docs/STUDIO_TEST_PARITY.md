# Test parity: Django Admin to MentoroAI Studio

What became of every test that existed before the Studio (`dev` at `39c4da6`)
and does not exist under the same name any more.

## The numbers

| | Tests |
|---|---:|
| Before the Studio, as the test loader counts them | 4,033 |
| Removed or renamed | −888 |
| Kept unchanged | 3,145 |
| New: Studio | +182 |
| New: publishing as one unit (`core/tests/test_publish_marker.py`) | +5 |
| New or renamed in kept files | +29 |
| **After the removal of the admin** | **3,361** |
| New: blueprints (`studio/tests/test_blueprints.py`) | +19 |
| **Now** | **3,380** |

Earlier reports named 4,024 and 3,285. Both left out the 9 tests in
`api/tests.py`, which lie outside the `tests` packages: 4,024 + 9 = 4,033. The
3,285 (3,294 with them) were counted before the follow-up review; it added
67 tests.

The number is smaller for one reason. The old tests checked the same rule once
per surface (admin form, admin bulk action, editorial workspace) and once per
content type, often in separate files, and many of them checked the inner
workings of the admin classes. The Studio has one surface and one workflow
service; its tests run every content type and role inside one test. A count of
tests is therefore no measure of coverage. The table below is.

## Categories

| | Meaning | Tests |
|---|---|---:|
| 1 | Gone with a purely technical admin surface | 303 |
| 2 | Replaced by a Studio test (or renamed) | 331 |
| 3 | Replaced because the requirement changed on purpose | 150 |
| 4 | Rule still valid, **no sufficient successor** at the time of the review. Added since; the successor is named | 104 |
| | Sum | 888 |

Unless a path is given, successors are in `studio/tests/`. A name starting with
a dot is a class in the file named before it.

## Every removed test, by class

| Test file before | Test classes | Tests | Category | Successor | Note |
|---|---|---:|:---:|---|---|
| `accounts/test_groups` | ContentArchivePermission | 1 | 3 | test_groups: editor cannot archive foreign content | Beta 12: editors have no write access to other people's content |
| `catalog/test_admin` | CatalogAdminInline, CatalogAdminSmoke | 5 | 1 | test_reference | Registration and inlines of the removed admin classes |
| `catalog/test_admin_tool_deletion_guard` | BulkDeletionGuard, GuardQueryContract | 7 | 1 | test_reference.ToolTests | The Studio deletes one tool at a time; there is no bulk delete |
| `catalog/test_admin_tool_deletion_guard` | DirectOrmDeleteStillCascades, PublicSurfacesAreUnaffected | 2 | 4 | test_contracts.DeletedToolTests | Scripts still cascade; public comparison leaves the tool out |
| `catalog/test_admin_tool_deletion_guard` | ReferencedToolIsProtected, UnreferencedToolStaysDeletable | 8 | 2 | test_reference.ToolTests | Used tool refused with its reason, unused tool deleted with its plans |
| `catalog/test_admin_tool_deletion_guard` | RolesAreUnchanged | 1 | 2 | test_reference.AccessTests | – |
| `compare/test_admin` | CompareAdmin | 1 | 1 | – | Registration and smoke tests of removed admin pages |
| `compare/test_draft_preview_admin` | DraftPreviewButton | 6 | 4 | test_contracts.ReadingTests | Preview link only for stored languages, new tab with noopener (role part: test_access) |
| `compare/test_draft_preview_admin` | NeverPublishedDraftPreview | 5 | 4 | test_contracts.NeverPublishedTests | Now for all four types |
| `compare/test_draft_preview_admin` | PreviewStaysOutOfPublicSurfaces | 3 | 2 | test_draft_isolation.EveryPublicPageTests | – |
| `compare/test_draft_preview_permissions` | DraftPreviewPermission | 3 | 3 | same file, new role matrix | Beta 12: drafts of others are closed to editors; login page is the site's own |
| `compare/test_published_edit_visibility` | ComparisonPublishedEditStaysOnline | 3 | 3 | test_editing.StatusAfterEditingTests, test_draft_isolation.EveryPublicPageTests | Editing moves to draft instead of review; the public page stays as proven before |
| `content/test_editorial_action_parity` | AdminBulkContract | 2 | 1 | – | Bulk actions existed in the admin list only |
| `content/test_editorial_action_parity` | EditorialActionFailure, PendingMarkerLifecycle, PublishMarkerReceiverRegistration, PublishMarkerScopeGuard | 17 | 4 | core/tests/test_publish_marker | The primitive is still in use; all four types, failure at every step |
| `content/test_editorial_action_parity` | EditorialActionParity | 24 | 1 | test_workflow.FullCycleTests | Compared admin and workspace; only one surface is left |
| `content/test_editorial_action_parity` | EditorialWorkspaceDelegation, PublishMarker, WorkspaceUsesTheSharedPrimitive | 13 | 2 | test_workflow.FullCycleTests (one revision per step, with its person) | – |
| `content/test_editorial_action_parity` | PromptContractRegression | 4 | 4 | test_contracts.DamagedBindingTests | Approval binds exactly the submitted version |
| `content/test_editorial_rework_loop` | ReworkLanguageParity | 7 | 4 | test_contracts.GermanTests, .FeedbackTests | Every Studio text has a German translation; feedback stays as written |
| `content/test_editorial_rework_loop` | ReworkLoopPerType, ReworkReasonValidation, ReworkSharedPrimitive, ReworkSurface | 19 | 2 | test_workflow.ReviewTests, .FullCycleTests | – |
| `content/test_editorial_rework_loop` | ReworkReasonEscaping | 2 | 4 | test_contracts.FeedbackTests | – |
| `content/test_editorial_rework_loop` | ReworkRolesAndOwnership | 8 | 2 | test_access, test_workflow.ReviewTests | – |
| `content/test_editorial_views` | ContentLinksOpenTheAdminInANewTab, NoWorkspaceContentFormRoutes | 7 | 3 | test_editing.CreateTests | Content opens in the Studio, no longer in the admin |
| `content/test_editorial_views` | EditorialModuleHelper, OtherEditorialTypesUseTheGenericPath, PromptEditorialViewNoDirectFSMCall, PromptOtherTransitionsRemainGeneric | 15 | 1 | test_workflow | Internals of the removed view module |
| `content/test_editorial_views` | MyContentAccess, MyContentUpdateAccess, ReviewQueueAccess, ReviewUpdateAccess, SubmitToReviewAccess | 18 | 2 | test_access | – |
| `content/test_editorial_views` | MyContentScope, MyContentUpdateWorkflow, PromptApprovalViaEditorialView, PromptStaleApprovalViaEditorialView, PromptSubmitViaEditorialView, ReviewQueueContent, ReviewUpdateWorkflow, SubmitToReviewWorkflow | 26 | 2 | test_workflow, test_editing.ListTests | – |
| `content/test_editorial_views` | NoLeakedTemplateComment | 2 | 4 | test_contracts.ReadingTests | – |
| `content/test_editorial_views` | PromptCorruptBindingViaEditorialView | 2 | 4 | test_contracts.DamagedBindingTests | Now a clear message instead of an error page |
| `content/test_features_open` | OpenBeta12TopicsAppear | 5 | 3 | test_features_open: no longer announced | The announced features exist now |
| `content/test_forms` | ContentEditorialForms | 1 | 1 | – | Import test of a removed form module |
| `content/test_tinymce_config` | TinyMCEBodyClass, TinyMCEContentCss, TinyMCEUnchangedContract, TinyMCEVisualState | 13 | 4 | test_contracts.TextEditorTests | Found while writing it: seven editor functions were missing in the Studio and are back |
| `content/test_upload_security` | AllowedImageFormat, RejectedFile, SafeFilename | 17 | 2 | test_media.UploadTests, .LibraryTests | Same rules, now for the Studio upload |
| `content/test_uploads` | TinymceImageList, TinymceUploadPermission, TinymceUploadStaff | 12 | 2 | test_media.UploadTests, .LibraryTests | Same rules, now for the Studio upload |
| `content/test_views_auth` | ContentEditorialAuth | 2 | 2 | test_access.PageAccessTests | – |
| `core/test_admin_richtext_security` | ComparisonReadonlyRichtextXSS, GuideReadonlyRichtextXSS, PromptReadonlyRichtextXSS, UseCaseReadonlyRichtextXSS | 9 | 2 | test_editing.SaveTests.test_no_page_runs_a_script_from_the_text | – |
| `core/test_context_processors` | NavActiveSectionContextProcessor | 1 | 2 | same file, renamed | Address, cache version or file name changed |
| `core/test_editorial_admin_permissions` | ChangelistAccessWithRole, ChangelistAccessWithoutRole, ObjectLevelChangePermission, WorkflowActionServerSideEnforcement | 8 | 3 | test_access.ObjectAccessTests, .ForeignWriteTests | Editors no longer edit foreign content; the rest is stricter than before |
| `core/test_editorial_delete_permissions` | ArchiveAndRestoreRemainAvailable, RootSingleDeleteAllowedForAdminAndSuperuser, RootSingleDeleteDeniedForAuthorAndEditor | 15 | 2 | test_access.ObjectAccessTests, test_revisions.DeleteAndRecoverTests | – |
| `core/test_editorial_delete_permissions` | BulkDeleteAllowedForAdminAndSuperuser, BulkDeleteDeniedForAuthorAndEditor, GuideSectionAdminIsReadOnlyForAuthors | 11 | 1 | test_access | Bulk delete and the separate section admin are gone |
| `core/test_editorial_exact_reversion` | ComparisonExactReversion, GuideExactReversion, PromptExactReversion, UseCaseExactReversion | 16 | 3 | test_revisions.ExactRestoreTests | Later rows and languages are removed as before; the result is always a draft |
| `core/test_editorial_exact_reversion` | PromptSubmitRevisionBinding, ReversionMarkerScope | 7 | 1 | test_revisions | Request marker of the admin's revert form |
| `core/test_editorial_inline_delete_permissions` | ComparisonToolEntryInlineDeletePermission, GuideItemInlineDeletePermission, GuideSectionInlineDeletePermission | 15 | 3 | test_editing.GuideRowTests, .ComparisonRowTests | Owners may remove sections and entries of their own draft; nobody else can |
| `core/test_editorial_reversion_registration` | AdminInstantiationDoesNotChangeGraph, EditorialReversionStartupOrder | 4 | 1 | – | Order of admin autodiscovery |
| `core/test_editorial_reversion_registration` | EditorialReversionManifest, PromptTagsAreDeferred | 3 | 3 | same file, new contract | Tags and catalogue entries are recorded now |
| `core/test_editorial_reversion_warning` | RevisionFormPermissionsAreUnchanged, RevisionFormWarning, WarningIsScopedToTheRevisionForm | 11 | 1 | test_revisions.RestoreTests | Warning inside the admin's revert form; the Studio lists what a restore changes |
| `core/test_editorial_review_binding_runtime` | AdminSmokeAfterSchemaChange | 5 | 4 | test_contracts.ReadingTests | Opening a page never writes |
| `core/test_editorial_review_binding_runtime` | WorkflowLeavesTheBindingEmpty | 10 | 3 | test_workflow, test_contracts.DamagedBindingTests | Every type is bound to its review now |
| `core/test_editorial_review_binding_schema` | ReviewBindingIsNotEditable | 5 | 2 | test_editing.SaveTests.test_protected_values_in_the_request_are_ignored | – |
| `core/test_editorial_revision_graph` | ComparisonRevisionGraph, GuideRevisionGraph, PromptRevisionGraph, UseCaseRevisionGraph, WorkflowNonRegression | 25 | 2 | test_revisions.RestoreTests, .ExactRestoreTests, test_workflow.FullCycleTests | Proven by restoring instead of by reading the stored rows |
| `core/test_editorial_revision_graph` | EditorialAdminSmoke, KnownWritePathLimitations | 7 | 1 | – | Limits of the removed admin pages |
| `core/test_editorial_translation_delete_permissions` | GuideSectionTranslationDeleteAllowedForAdminAndSuperuser, GuideSectionTranslationDeleteRefusalCodes, TranslationDeleteAllowedForAdminAndSuperuser, TranslationDeleteLinkHiddenForAuthorAndEditor, TranslationDeleteRefusedForAuthorAndEditor | 24 | 2 | test_revisions.DeleteAndRecoverTests, test_access | – |
| `core/test_editorial_translation_delete_permissions` | ParentGuideResolution | 6 | 1 | – | Helper for the separate section admin |
| `core/test_public_inventory_cache` | PublicInventoryCacheVersionBump | 2 | 2 | same file, renamed | Address, cache version or file name changed |
| `core/test_review_invalidation` | NoRuntimeActivation | 1 | 1 | – | Checked that admin modules do not import a function |
| `core/test_tinymce_content_styles` | SharedStylesheet | 1 | 2 | same file, renamed | Address, cache version or file name changed |
| `glossary/test_admin` | GlossaryAdmin | 1 | 1 | – | Registration and smoke tests of removed admin pages |
| `guides/test_admin` | IsStarterAdminConflict | 2 | 2 | test_workflow.RefusalTests, test_draft_isolation.StarterGuideTests | – |
| `guides/test_admin` | IsStarterAdminForm | 3 | 2 | test_editing.GuideRowTests | – |
| `guides/test_admin_draft_preview_button` | DraftPreviewButton | 7 | 4 | test_contracts.ReadingTests | Preview link only for stored languages, new tab with noopener (role part: test_access) |
| `guides/test_admin_draft_preview_button` | PreviewStaysOutOfPublicSurfaces | 1 | 2 | test_draft_isolation.EveryPublicPageTests | – |
| `guides/test_draft_preview_security` | DraftPreviewPermission | 3 | 3 | same file, new role matrix | Beta 12: drafts of others are closed to editors; login page is the site's own |
| `guides/test_signals` | GuideSectionSignals, MoveParentToReviewHelper | 10 | 3 | test_editing.StatusAfterEditingTests | A changed section reopens the guide as a draft, inside the same save |
| `prompts/test_admin` | PromptAdmin | 2 | 1 | – | Registration and smoke tests of removed admin pages |
| `prompts/test_admin_review_approval` | ActionDispatchApproval, ActionRegistration, ErrorClassification, MixedStatusMatrix, MultiPromptIsolation, NoDuplicatedLogic, NoFurtherActivation, OtherEditorialTypesUnchanged, PartialFailure, QuerySetStability | 35 | 1 | test_workflow | Dispatch and batches of the admin list; the Studio handles one item per request |
| `prompts/test_admin_review_approval` | CorruptBinding | 2 | 4 | test_contracts.DamagedBindingTests, core/tests/test_publish_marker | – |
| `prompts/test_admin_review_approval` | Permission, SinglePromptSuccess, StalePayloadAdmin | 11 | 2 | test_workflow, test_access | – |
| `prompts/test_admin_review_edit_guard` | ActionIsolationUnchanged, AddChangeform, MissingBaselineFailClosed, RequestLifecycleCleanup, StaticSafety | 18 | 1 | test_editing | Request-local bookkeeping of the admin form |
| `prompts/test_admin_review_edit_guard` | ErrorAndRollback, NoOpUnchangedSave, NonFingerprintRelevantChange, NonInvalidatableStatus, PayloadChangeApproved, PayloadChangeReview, ReversionAndLogEntry, TagsAndTools | 29 | 2 | test_editing.SaveTests, .StatusAfterEditingTests | – |
| `prompts/test_admin_review_edit_guard` | Permissions | 5 | 3 | test_access.ForeignWriteTests | Editors no longer edit foreign prompts |
| `prompts/test_admin_review_edit_guard` | PublicSlugPreservation | 8 | 2 | test_draft_isolation.EveryPublicPageTests, .AddressAndLanguageTests | Published address survives every edit |
| `prompts/test_admin_review_edit_guard` | QueryAndLockContract | 3 | 4 | test_contracts.LockingTests | – |
| `prompts/test_admin_review_publish` | ActionDispatchPublish, ActionRegistration, MixedSelection, NoDuplicatedLogic, NoRuntimeActivation, OtherEditorialTypesUnchanged | 22 | 1 | test_workflow | Dispatch and batches of the admin list; the Studio handles one item per request |
| `prompts/test_admin_review_publish` | D1VisibilityCompatibility, EditorialViewPublish, PublishPermission, SinglePublishContract | 18 | 2 | test_workflow, test_access | – |
| `prompts/test_admin_review_publish` | IntegrityFailure | 3 | 4 | test_contracts.DamagedBindingTests, core/tests/test_publish_marker | – |
| `prompts/test_admin_review_submission` | ActionDispatchEndToEnd, ActionDispatchMalformedIndexSecurity, ActionDispatchSelection, ActionRegistration, ErrorClassification, MixedStatusMatrix, MultiPromptIsolation, NoDuplicatedLogic, NoFurtherActivation, OtherEditorialTypesUnchanged, PartialFailure, QuerySetStability | 47 | 1 | test_workflow | Dispatch and batches of the admin list; the Studio handles one item per request |
| `prompts/test_admin_review_submission` | Permission, SinglePromptSuccess | 6 | 2 | test_workflow, test_access | – |
| `prompts/test_admin_revision_revert_guard` | ErrorAndRollback, QueryAndLockContract, RequestStateLifecycle, RevertPreviewAndInvalidPost, StaticSafety | 21 | 1 | test_revisions | Internals of the admin's revert view |
| `prompts/test_admin_revision_revert_guard` | NormalPublishedEditContract, Permissions | 6 | 2 | test_revisions.RestoreTests, test_access | – |
| `prompts/test_admin_revision_revert_guard` | Recover, RevertFieldMatrix, RevertNoPayloadChange, RevertPayloadChange, RevertReviewBindingFailClosed, RevertReviewBindingReconstruction, RevertStatusMatrix | 48 | 3 | test_revisions.RestoreTests, .DeleteAndRecoverTests | A restore never brings back a status or an approval, so nothing has to be reconstructed |
| `prompts/test_author_snapshot` | AdminPublishPath, EditorialViewPublishPath | 6 | 2 | test_author_snapshot.StudioPublishTests | – |
| `prompts/test_draft_preview_admin` | DraftPreviewButton | 7 | 4 | test_contracts.ReadingTests | Preview link only for stored languages, new tab with noopener (role part: test_access) |
| `prompts/test_draft_preview_admin` | PreviewStaysOutOfPublicSurfaces | 2 | 2 | test_draft_isolation.EveryPublicPageTests | – |
| `prompts/test_draft_preview_permissions` | DraftPreviewPermission | 3 | 3 | same file, new role matrix | Beta 12: drafts of others are closed to editors; login page is the site's own |
| `prompts/test_review_approval` | AuditRevisionGraph | 1 | 3 | same file, new contract | Tags are recorded in the revision now |
| `prompts/test_review_approval` | NoRuntimeActivation | 3 | 1 | – | Checked which admin module imports what |
| `prompts/test_review_edit_guard` | AliasAndProxy, AtomicContext, BaselineCapture, BaselineValidation, NoRuntimeActivation, ReversionContext, Rollback, StaleCaller, StaticSafety | 45 | 1 | – | Module removed: compare-before-and-after helper for the admin form |
| `prompts/test_review_edit_guard` | AuthorDisplayNonChange, LiveSnapshot, NoPayloadChange, NonInvalidatableStatus, PayloadChangeApproved, PayloadChangeReview | 27 | 2 | test_editing.StatusAfterEditingTests; prompts/tests/test_review_payload | Any stored change reopens the content, for all types |
| `prompts/test_review_edit_guard` | QueryAndLockContract | 5 | 4 | test_contracts.LockingTests | – |
| `prompts/test_review_payload` | NoRuntimeActivation | 3 | 1 | – | Checked which admin module imports what |
| `prompts/test_review_publish` | PublishSuccess | 1 | 3 | test_review_publish: admin publishes | Editors no longer publish foreign prompts |
| `prompts/test_review_submission` | NoRuntimeActivation | 2 | 1 | – | Checked which admin module imports what |
| `prompts/test_review_submission` | RevisionGraph | 1 | 3 | same file, new contract | Tags are recorded in the revision now |
| `usecases/test_admin` | TestAdmin | 2 | 1 | – | Registration and smoke tests of removed admin pages |
| `usecases/test_draft_preview_admin` | DraftPreviewButton | 7 | 4 | test_contracts.ReadingTests | Preview link only for stored languages, new tab with noopener (role part: test_access) |
| `usecases/test_draft_preview_admin` | NeverPublishedDraftPreview | 5 | 4 | test_contracts.NeverPublishedTests | Now for all four types |
| `usecases/test_draft_preview_admin` | PreviewStaysOutOfPublicSurfaces | 3 | 2 | test_draft_isolation.EveryPublicPageTests | – |
| `usecases/test_draft_preview_permissions` | DraftPreviewPermission | 3 | 3 | same file, new role matrix | Beta 12: drafts of others are closed to editors; login page is the site's own |
| `usecases/test_published_edit_visibility` | UseCasePublishedEditStaysOnline | 4 | 3 | test_editing.StatusAfterEditingTests, test_draft_isolation.EveryPublicPageTests | Editing moves to draft instead of review; the public page stays as proven before |

## Checking it again

Run this in a checkout of `39c4da6` and in this one, and compare the names:

```python
import django; django.setup()
from django.conf import settings
from django.test.utils import get_runner
from unittest import TestSuite

def ids(suite):
    for test in suite:
        yield from ids(test) if isinstance(test, TestSuite) else [test.id()]

found = list(ids(get_runner(settings)().build_suite()))
assert len(found) == len(set(found))
assert not [name for name in found if "_FailedTest" in name]
print(len(found))
```

