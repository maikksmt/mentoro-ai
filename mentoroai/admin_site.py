"""
The Django Admin, reduced to technical and operational administration.

Editorial content, catalogue, glossary, tags and media are managed in MentoroAI
Studio. None of their models may be registered here, see
:data:`STUDIO_MANAGED_APPS`.
"""
from django.contrib import admin

#: Apps whose models belong to the Studio. Our own ones simply have no
#: ``admin`` module; ``filer`` and ``taggit`` ship one and are unregistered
#: after autodiscovery (:func:`unregister_studio_models`).
STUDIO_MANAGED_APPS = frozenset(
    {
        "catalog",
        "compare",
        "easy_thumbnails",
        "filer",
        "glossary",
        "guides",
        "prompts",
        "taggit",
        "usecases",
    }
)

_APP_ORDER = ("auth", "account", "socialaccount", "newsletter", "django_celery_beat", "sites")


class MentoroAdminSite(admin.AdminSite):
    site_header = "MentoroAI Admin"
    site_title = "MentoroAI"
    index_title = "Administration"

    def has_permission(self, request):
        """
        ``is_staff`` alone is not enough: somebody without a permission on any
        model registered here has no technical task here. That is what keeps
        authors and editors who still carry the staff flag from the time the
        admin was the editorial tool out, without touching their accounts.
        """
        if not super().has_permission(request):
            return False
        user = request.user
        if user.is_superuser:
            return True
        registered = {(model._meta.app_label, model._meta.model_name) for model in self._registry}
        for permission in user.get_all_permissions():
            app_label, _, codename = permission.partition(".")
            if (app_label, codename.partition("_")[2]) in registered:
                return True
        return False

    def get_app_list(self, request, app_label=None):
        app_list = super().get_app_list(request, app_label)
        app_list.sort(
            key=lambda app: (
                _APP_ORDER.index(app["app_label"])
                if app["app_label"] in _APP_ORDER
                else len(_APP_ORDER)
            )
        )
        return app_list


def unregister_studio_models(site) -> None:
    for model in list(site._registry):
        if model._meta.app_label in STUDIO_MANAGED_APPS:
            site.unregister(model)
