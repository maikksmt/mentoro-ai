from django.urls import path

from .views import GlossaryDetailView, GlossaryListView

app_name = "glossary"

urlpatterns = [
    path("", GlossaryListView.as_view(), name="list"),
    path("<slug:slug>/", GlossaryDetailView.as_view(), name="detail"),
]
