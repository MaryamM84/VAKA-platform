from rest_framework import serializers

from .models import Notification, NotificationType


class NotificationSerializer(serializers.ModelSerializer):
    type = serializers.CharField(source="notification_type", read_only=True)

    class Meta:
        model = Notification
        fields = (
            "notification_id",
            "type",
            "title",
            "message",
            "is_read",
            "requires_action",
            "entity_type",
            "entity_id",
            "metadata",
            "created_at",
            "read_at",
        )
        read_only_fields = fields


class NotificationListResponseSerializer(serializers.Serializer):
    count = serializers.IntegerField(min_value=0)
    unread_count = serializers.IntegerField(min_value=0)
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = NotificationSerializer(many=True)


class NotificationUnreadCountSerializer(serializers.Serializer):
    unread_count = serializers.IntegerField(min_value=0)


class NotificationMarkReadResponseSerializer(serializers.Serializer):
    notification_id = serializers.UUIDField()
    is_read = serializers.BooleanField()
    read_at = serializers.DateTimeField(allow_null=True)
    unread_count = serializers.IntegerField(min_value=0)


class NotificationMarkAllReadResponseSerializer(serializers.Serializer):
    updated_count = serializers.IntegerField(min_value=0)
    unread_count = serializers.IntegerField(min_value=0)
