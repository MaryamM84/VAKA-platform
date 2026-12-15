
"""API serializers for advisory AI task analysis."""

from rest_framework import serializers
from drf_spectacular.utils import extend_schema_field

from ai.services.task_consistency import TaskConsistencyStatus

from .serializers import (
    TaskCreateSerializer,
    TaskReadSerializer,
)

class TaskConsistencyOutcomeSerializer(serializers.Serializer):
    """Public representation of an AI consistency outcome."""

    status = serializers.ChoiceField(
        choices=[item.value for item in TaskConsistencyStatus]
    )

    ai_available = serializers.BooleanField()
    needs_review = serializers.BooleanField()
    is_advisory = serializers.BooleanField()
    message = serializers.CharField()

    title_description_consistent = serializers.BooleanField(
        allow_null=True
    )

    duration_is_reasonable = serializers.BooleanField(
        allow_null=True
    )

    suggested_duration_minutes = serializers.IntegerField(
        min_value=1,
        max_value=300,
        allow_null=True,
    )

    reason = serializers.CharField(allow_null=True)


class TaskCreateResponseSerializer(TaskCreateSerializer):
    """Existing task response extended with advisory AI analysis."""

    ai_consistency = serializers.SerializerMethodField()

    class Meta(TaskCreateSerializer.Meta):
        fields = [
            *TaskCreateSerializer.Meta.fields,
            "ai_consistency",
        ]

    @extend_schema_field(TaskConsistencyOutcomeSerializer)
    def get_ai_consistency(self, obj):
        return self.context["ai_consistency"]

class TaskPublishResponseSerializer(TaskReadSerializer):
    """Published task with advisory AI consistency analysis."""

    ai_consistency = serializers.SerializerMethodField()

    class Meta(TaskReadSerializer.Meta):
        fields = [
            *TaskReadSerializer.Meta.fields,
            "ai_consistency",
        ]

    @extend_schema_field(TaskConsistencyOutcomeSerializer)
    def get_ai_consistency(self, obj):
        return self.context["ai_consistency"]

