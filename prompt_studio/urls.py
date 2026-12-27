from django.urls import path

from .views import PromptStudioView

app_name = "prompt_studio"

urlpatterns = [
    path("", PromptStudioView.as_view(), name="workspace"),
]
