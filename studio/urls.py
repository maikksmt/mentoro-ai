from django.urls import path

from studio.views import (
    content,
    dashboard,
    entry_import,
    media,
    reference,
    reviews,
    revisions,
)

app_name = "studio"

_object = "content/<slug:type_key>/<int:pk>/"

urlpatterns = [
    path("", dashboard.DashboardView.as_view(), name="dashboard"),
    path("feedback/read/", dashboard.AcknowledgeNotificationsView.as_view(), name="feedback_read"),
    path("help/", dashboard.HelpView.as_view(), name="help"),
    path("help/layouts/", dashboard.LayoutExamplesView.as_view(), name="layout_examples"),
    path("blueprints/", dashboard.BlueprintPickerView.as_view(), name="blueprint_picker"),
    # Content
    path("content/", content.ContentListView.as_view(), name="content"),
    path("content/new/", content.ChooseTypeView.as_view(), name="content_choose"),
    path("content/link-targets/", content.LinkLookupView.as_view(), name="link_targets"),
    path("content/import/", entry_import.EntryImportView.as_view(), name="content_import"),
    path("content/deleted/", revisions.DeletedView.as_view(), name="deleted"),
    path(
        "content/deleted/<slug:type_key>/<int:version_id>/recover/",
        revisions.RecoverView.as_view(), name="recover",
    ),
    path("content/<slug:type_key>/", content.ContentListView.as_view(), name="content_type"),
    path("content/<slug:type_key>/new/", content.ContentCreateView.as_view(), name="content_new"),
    path(_object, content.ContentEditView.as_view(), name="content_edit"),
    path(f"{_object}preview/<slug:language>/", content.ContentPreviewView.as_view(), name="content_preview"),
    path(f"{_object}public/<slug:language>/", content.PublicPageView.as_view(), name="public_page"),
    path(f"{_object}changes/", content.ContentChangesView.as_view(), name="content_changes"),
    path(f"{_object}export/", entry_import.EntryExportView.as_view(), name="content_export"),
    path(f"{_object}history/", revisions.HistoryView.as_view(), name="content_history"),
    path(f"{_object}history/<int:version_id>/", revisions.VersionView.as_view(), name="content_version"),
    path(f"{_object}delete/", content.ContentDeleteView.as_view(), name="content_delete"),
    path(
        f"{_object}translations/<slug:language>/delete/",
        content.TranslationDeleteView.as_view(), name="translation_delete",
    ),
    path(f"{_object}action/<slug:action>/", content.ContentActionView.as_view(), name="content_action"),
    # Reviews
    path("reviews/", reviews.ReviewQueueView.as_view(), name="reviews"),
    path("reviews/<slug:type_key>/<int:pk>/", reviews.ReviewDetailView.as_view(), name="review"),
    # Media
    path("media/", media.MediaLibraryView.as_view(), name="media"),
    path("media/picker/", media.MediaPickerView.as_view(), name="media_picker"),
    path("media/upload/", media.MediaUploadView.as_view(), name="media_upload"),
    path("media/<int:pk>/", media.MediaDetailView.as_view(), name="media_detail"),
    path("media/<int:pk>/delete/", media.MediaDeleteView.as_view(), name="media_delete"),
]

for _name, _list, _edit, _delete in (
    ("tools", reference.ToolListView, reference.ToolEditView, reference.ToolDeleteView),
    ("categories", reference.CategoryListView, reference.CategoryEditView, reference.CategoryDeleteView),
    ("tags", reference.TagListView, reference.TagEditView, reference.TagDeleteView),
    ("glossary", reference.GlossaryListView, reference.GlossaryEditView, reference.GlossaryDeleteView),
):
    urlpatterns += [
        path(f"{_name}/", _list.as_view(), name=_name),
        path(f"{_name}/new/", _edit.as_view(), name=f"{_name}_new"),
        path(f"{_name}/<int:pk>/", _edit.as_view(), name=f"{_name}_edit"),
        path(f"{_name}/<int:pk>/delete/", _delete.as_view(), name=f"{_name}_delete"),
    ]

for _name, _history, _version in (
    ("tools", reference.ToolHistoryView, reference.ToolVersionView),
    ("categories", reference.CategoryHistoryView, reference.CategoryVersionView),
    ("glossary", reference.GlossaryHistoryView, reference.GlossaryVersionView),
):
    urlpatterns += [
        path(f"{_name}/<int:pk>/history/", _history.as_view(), name=f"{_name}_history"),
        path(f"{_name}/<int:pk>/history/<int:version_id>/", _version.as_view(), name=f"{_name}_version"),
    ]
