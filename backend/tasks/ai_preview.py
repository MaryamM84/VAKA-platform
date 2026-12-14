"""Read-only advisory AI checks for employer task forms."""

from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.generics import GenericAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle

from ai.services.task_consistency import TaskConsistencyService

from .ai_serializers import TaskConsistencyOutcomeSerializer
from .permissions import IsEmployer
from .serializers import RejectUnexpectedFieldsMixin


class TaskConsistencyPreviewInputSerializer(
    RejectUnexpectedFieldsMixin, serializers.Serializer
):
    """Only the fields needed for AT-01 are sent for analysis."""

    title = serializers.CharField(max_length=180)
    description = serializers.CharField()
    estimated_duration_minutes = serializers.IntegerField(
        min_value=1, max_value=300
    )


class TaskConsistencyPreviewThrottle(UserRateThrottle):
    """Limit repeated paid preview requests per authenticated user."""

    scope = "task_consistency_preview"
    rate = "20/hour"


class TaskConsistencyPreviewView(GenericAPIView):
    """Check draft form data without creating or publishing a task."""

    permission_classes = [IsAuthenticated, IsEmployer]
    throttle_classes = [TaskConsistencyPreviewThrottle]
    serializer_class = TaskConsistencyPreviewInputSerializer

    @extend_schema(
        operation_id="tasks_ai_consistency_preview",
        tags=["Tasks"],
        summary="Preview advisory AI task consistency",
        description=(
            "Analyzes title, description and estimated duration without "
            "creating, updating or publishing a task. AI unavailability "
            "returns an advisory unavailable outcome, not a validation error."
        ),
        request=TaskConsistencyPreviewInputSerializer,
        responses={200: TaskConsistencyOutcomeSerializer},
    )
    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        outcome = TaskConsistencyService().analyze(
            **serializer.validated_data
        )

        return Response(outcome.to_dict(), status=status.HTTP_200_OK)
