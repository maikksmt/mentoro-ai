from django.apps import AppConfig
from django.db.models.signals import post_delete, pre_save
from django.utils.translation import gettext_lazy as _


class StudioConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "studio"
    verbose_name = _("MentoroAI Studio")

    def ready(self):
        from filer.models import Image

        # The smaller copies go with their original, whoever deletes it.
        post_delete.connect(_remove_copies, sender=Image, dispatch_uid="image-copies-deleted")
        pre_save.connect(_remove_copies_of_moved_file, sender=Image, dispatch_uid="image-copies-moved")


def _remove_copies(sender, instance, **kwargs):
    from core.image_variants import remove

    if instance.file:
        remove(instance.file.name)


def _remove_copies_of_moved_file(sender, instance, **kwargs):
    """Filer moves a file that is replaced or made private in the admin. What
    was public before must not stay reachable as a copy."""
    from core.image_variants import remove

    before = sender.objects.filter(pk=instance.pk).values_list("file", flat=True).first() if instance.pk else None
    if before and (before != instance.file.name or not instance.is_public):
        remove(before)
