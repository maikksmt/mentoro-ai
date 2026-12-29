from __future__ import annotations

from typing import Any

from django.core.checks import Error, register
from django.core.exceptions import ImproperlyConfigured

from .encryption import storage_keys


@register()
def usable_storage_keys(app_configs: Any, **kwargs: Any) -> list[Error]:
    try:
        storage_keys()
    except ImproperlyConfigured as error:
        return [Error(str(error), id="prompt_studio.E001")]
    return []
