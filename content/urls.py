from django.urls import path

from .views import ai_history, home

app_name = "content"

urlpatterns = [
    path("", home.HomePageView.as_view(), name="home"),
    path("ai-history/", ai_history.AiHistoryView.as_view(), name="ai-history"),
]
