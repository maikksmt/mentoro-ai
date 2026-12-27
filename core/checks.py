"""System checks of the project."""
from pathlib import Path

from django.conf import settings
from django.core.checks import Tags, Warning, register


@register(Tags.translation)
def compiled_translations(app_configs, **kwargs):
    """
    Django reads the compiled .mo files, which are not in the repository. When
    they are missing or older than the .po files, pages show new texts in
    English and changed ones in their old wording, without any error.
    """
    outdated = [
        source
        for folder in settings.LOCALE_PATHS
        for source in sorted(Path(folder).glob("*/LC_MESSAGES/*.po"))
        if not _is_current(source, source.with_suffix(".mo"))
    ]
    if not outdated:
        return []
    names = ", ".join("/".join(source.parts[-4:]) for source in outdated)
    return [
        Warning(
            f"Translations are not compiled or out of date: {names}",
            hint="Run 'python manage.py compilemessages' and restart the server.",
            id="mentoroai.W001",
        )
    ]


def _is_current(source: Path, compiled: Path) -> bool:
    return compiled.exists() and compiled.stat().st_mtime >= source.stat().st_mtime
