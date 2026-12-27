from django.apps import AppConfig


class PromptStudioConfig(AppConfig):
    """
    The public Prompt Studio.

    It has no models on purpose: what visitors write there stays in their
    browser. Ready-made templates are the published content of ``prompts``.
    """

    name = "prompt_studio"
