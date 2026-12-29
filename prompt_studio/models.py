from __future__ import annotations

from django.conf import settings
from django.db import models

from .encryption import decrypt, decrypt_with, encrypt

# Neither model is registered in the Django Admin, on purpose: only the user sees
# the projects, on the page of the Prompt Studio. prompt_studio/tests/test_account.py
# checks it.


class AccountStorage(models.Model):
    """
    A user decided to store projects in the account.

    The row is that decision. Without it nothing is accepted, and removing it
    removes every project.
    """

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="prompt_storage")
    enabled_at = models.DateTimeField(auto_now_add=True)
    #: Only if the user chose an extra password: what the browser needs to check it
    #: (id, salt, rounds, a sealed test value). The password never comes here.
    lock = models.JSONField(null=True, blank=True)

    def __str__(self) -> str:
        return f"Prompt storage {self.pk}"


class StoredProject(models.Model):
    """One project of the Prompt Studio, encrypted. Name and text are never in plain columns."""

    storage = models.ForeignKey(AccountStorage, on_delete=models.CASCADE, related_name="projects")
    project_id = models.UUIDField()
    #: Changes with every save. A browser names the one it knows, so that it cannot overwrite a newer state.
    revision = models.UUIDField()
    summary = models.BinaryField()
    content = models.BinaryField()
    #: Sealed by the browser with the extra password: the server cannot read it at all.
    sealed = models.BooleanField(default=False)
    #: Bytes as received, for the limit per account.
    size = models.PositiveIntegerField()
    updated_at = models.DateTimeField()

    class Meta:
        ordering = ("-updated_at", "-pk")
        constraints = (models.UniqueConstraint(fields=("storage", "project_id"), name="prompt_project_once_per_account"),)

    def __str__(self) -> str:
        return f"Prompt project {self.project_id}"

    def _place(self, part: str) -> str:
        return f"{part}|{self.storage_id}|{self.project_id}"

    def write(self, *, summary: str, content: str) -> None:
        self.summary = encrypt(summary, self._place("summary"))
        self.content = encrypt(content, self._place("content"))

    def renew(self) -> bool:
        """Encrypt with the newest key what an older one opened. Says whether anything changed; does not save."""
        summary, summary_key = decrypt_with(self.summary, self._place("summary"))
        content, content_key = decrypt_with(self.content, self._place("content"))
        if not summary_key and not content_key:
            return False
        self.write(summary=summary, content=content)
        return True

    def read_summary(self) -> str:
        return decrypt(self.summary, self._place("summary"))

    def read_content(self) -> str:
        return decrypt(self.content, self._place("content"))
