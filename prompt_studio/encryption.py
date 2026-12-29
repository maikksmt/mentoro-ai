"""
Encryption of the projects that lie in an account.

The keys are in the environment of the server, not in the database. A copy of the
database alone, such as a backup, therefore reveals no prompt. Whoever controls
the running server can read them, because signing in is all a user needs to open a
project. Users who want to exclude that, too, choose an extra password; then the
browser has already sealed what arrives here (static/js/prompt-studio/account.js).
"""
from __future__ import annotations

import base64
import binascii
import logging
import os
import zlib

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

KEY_BYTES = 32
NONCE_BYTES = 12

logger = logging.getLogger("django.prompt_studio")


class Undecipherable(Exception):
    """No configured key opens the data, or the data was changed."""


def storage_keys() -> tuple[bytes, ...]:
    """The keys, newest first. Without one, accounts cannot store projects."""
    keys = []
    for text in settings.PROMPT_STORAGE_KEYS:
        try:
            key = base64.b64decode(text, altchars=b"-_", validate=True)
        except (binascii.Error, ValueError):
            key = b""
        if len(key) != KEY_BYTES:
            # Never the value itself: this text ends up in logs.
            raise ImproperlyConfigured("DJANGO_PROMPT_STORAGE_KEYS: every key must be 32 bytes in Base64.")
        keys.append(key)
    return tuple(keys)


def is_available() -> bool:
    """An unusable key switches the function off. The rest of the page does not depend on it."""
    try:
        return bool(storage_keys())
    except ImproperlyConfigured as error:
        logger.error("%s Projects in accounts are switched off until this is corrected.", error)
        return False


def encrypt(text: str, place: str) -> bytes:
    """``place`` binds the result to where it is stored, so that rows cannot be exchanged."""
    nonce = os.urandom(NONCE_BYTES)
    return nonce + AESGCM(storage_keys()[0]).encrypt(nonce, zlib.compress(text.encode()), place.encode())


def decrypt_with(data: bytes, place: str) -> tuple[str, int]:
    """The text and the position of the key that opened it. 0 is the key in use."""
    data = bytes(data)
    for position, key in enumerate(storage_keys()):
        try:
            packed = AESGCM(key).decrypt(data[:NONCE_BYTES], data[NONCE_BYTES:], place.encode())
        except (InvalidTag, ValueError):
            continue
        return zlib.decompress(packed).decode(), position
    raise Undecipherable


def decrypt(data: bytes, place: str) -> str:
    return decrypt_with(data, place)[0]
