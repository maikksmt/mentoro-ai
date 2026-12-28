from django.urls import path

from .views import comparison_gone

app_name = "compare"

# The names stay: stored comparisons still build their former address.
urlpatterns = [
    path("", comparison_gone, name="index"),
    path("<slug:slug>/", comparison_gone, name="detail"),
]
