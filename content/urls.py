from django.urls import path

from .views import home

app_name = "content"

urlpatterns = [
    path("", home.HomePageView.as_view(), name="home"),
]
