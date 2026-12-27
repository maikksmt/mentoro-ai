# core/apps.py
from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core"

    def ready(self):
        import core.authz
        import core.checks  # noqa: F401
        from core.reversion_registration import register_editorial_reversion_models

        # Version history belongs to the content, not to a user interface:
        # registered here, it works with or without the Django Admin.
        register_editorial_reversion_models()
