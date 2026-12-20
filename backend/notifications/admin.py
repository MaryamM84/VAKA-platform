from django.contrib import admin
from django.utils import timezone

from .models import Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = (
        "notification_id",
        "notification_type",
        "recipient_user",
        "entity_type",
        "entity_id",
        "is_read",
        "requires_action",
        "created_at",
    )
    list_filter = (
        "notification_type",
        "entity_type",
        "is_read",
        "requires_action",
        "created_at",
    )
    search_fields = (
        "recipient_user__phone",
        "recipient_user__full_name",
        "title",
        "message",
        "entity_id",
        "event_key",
    )
    readonly_fields = ("notification_id", "created_at", "read_at")
    ordering = ("-created_at",)
    actions = ("mark_as_read", "mark_as_unread", "resolve_required_action")

    @admin.action(description="Mark selected notifications as read")
    def mark_as_read(self, request, queryset):
        queryset.filter(is_read=False).update(is_read=True, read_at=timezone.now())

    @admin.action(description="Mark selected notifications as unread")
    def mark_as_unread(self, request, queryset):
        queryset.update(is_read=False, read_at=None)

    @admin.action(description="Resolve required action for selected notifications")
    def resolve_required_action(self, request, queryset):
        queryset.filter(requires_action=True).update(requires_action=False)
