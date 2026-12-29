from django.apps import AppConfig


class PromptStudioConfig(AppConfig):
    """
    The public Prompt Studio.

    What visitors write there stays in their browser. The only models hold the
    projects that signed-in users decided to store in their account. Ready-made
    templates are the published content of ``prompts``.
    """

    name = "prompt_studio"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from . import checks  # noqa: F401
