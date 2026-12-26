from typing import ClassVar

from django.contrib import admin

from .models import Subscriber


@admin.register(Subscriber)
class SubscriberAdmin(admin.ModelAdmin):
    list_display: ClassVar[tuple[str, ...]] = (
        "email", "double_opt_in", "is_subscribed", "created_at", "unsubscribed_at",
    )
    search_fields: ClassVar[tuple[str, ...]] = ("email",)
    readonly_fields: ClassVar[tuple[str, ...]] = ("confirmed_at", "unsubscribed_at")
