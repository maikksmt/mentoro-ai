from django.urls import path

from .account import LockView, ProjectListView, ProjectView, SettingsView
from .views import PromptStudioView

app_name = "prompt_studio"

urlpatterns = [
    path("", PromptStudioView.as_view(), name="workspace"),
    path("account/", ProjectListView.as_view(), name="account"),
    path("account/lock/", LockView.as_view(), name="account_lock"),
    path("account/<uuid:project_id>/", ProjectView.as_view(), name="account_project"),
    path("account-settings/", SettingsView.as_view(), name="account_settings"),
]
