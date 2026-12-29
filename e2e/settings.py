"""Settings of the browser tests: own database, own media folder, no mail."""
import os
import tempfile

import dj_database_url

from mentoroai.settings import *

DEBUG = True
DATABASES = {"default": dj_database_url.parse(os.environ["E2E_DATABASE_URL"])}
if not DATABASES["default"]["NAME"].endswith("_e2e"):
    raise RuntimeError("The browser tests delete all data. Their database must be named *_e2e.")
MEDIA_ROOT = os.environ.get("E2E_MEDIA_ROOT") or tempfile.mkdtemp(prefix="mentoroai-e2e-")
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
# Turns on the storage in accounts. Any 32 bytes do; the data is thrown away.
PROMPT_STORAGE_KEYS = ["ZTJlLXRlc3RzLW9ubHktbm90LWEtcmVhbC1rZXktISE="]
