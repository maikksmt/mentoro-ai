from django.apps import AppConfig
from django.contrib.admin.apps import AdminConfig


class MentoroAdminConfig(AdminConfig):
    default_site = "mentoroai.admin_site.MentoroAdminSite"

    def ready(self):
        super().ready()
        from django.contrib import admin

        from mentoroai.admin_site import unregister_studio_models

        unregister_studio_models(admin.site)


class MentoroAIConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "mentoroai"
