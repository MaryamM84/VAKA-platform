"""Public landing endpoints using the existing discovery visibility policy."""
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.public_profile_views import public_worker_queryset
from offers.models import Bid, BidStatus
from tasks.models import Task, TaskCategory
from tasks.serializers import TaskCategorySerializer, TaskDiscoverySerializer
from tasks.views import TaskDiscoveryQueryMixin


class LandingStatsSerializer(serializers.Serializer):
    specialists_count = serializers.IntegerField(min_value=0)
    published_tasks_count = serializers.IntegerField(min_value=0)
    collaborations_count = serializers.IntegerField(min_value=0)
    satisfaction_percent = serializers.FloatField(allow_null=True)
    period = serializers.CharField()


class LandingStatsView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(tags=["Landing"], auth=[], summary="Real platform statistics",
                   responses=LandingStatsSerializer)
    def get(self, request):
        published = Task.objects.filter(deleted_at__isnull=True, published_at__isnull=False)
        return Response(LandingStatsSerializer({
            "specialists_count": public_worker_queryset().count(),
            "published_tasks_count": published.count(),
            "collaborations_count": Bid.objects.filter(
                status=BidStatus.ACCEPTED, task_id__in=published.values("pk"),
            ).values("task_id").distinct().count(),
            # Rating averages exist, but no approved satisfaction-percent
            # definition is present in the product contract.
            "satisfaction_percent": None,
            "period": "ALL_TIME",
        }).data)


class LandingRecommendationInputSerializer(serializers.Serializer):
    category_id = serializers.PrimaryKeyRelatedField(
        source="category", queryset=TaskCategory.objects.filter(is_active=True),
        pk_field=serializers.UUIDField(),
    )
    duration_minutes = serializers.IntegerField(min_value=1, max_value=300)
    mode = serializers.ChoiceField(choices=["ANY", "IN_PERSON", "REMOTE"])
    include_subcategories = serializers.BooleanField(default=False)


class LandingRecommendationOutputSerializer(serializers.Serializer):
    category = TaskCategorySerializer()
    tasks = TaskDiscoverySerializer(many=True)
    mode_supported = serializers.BooleanField()
    reason = serializers.CharField()


class LandingRecommendationView(TaskDiscoveryQueryMixin, APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(tags=["Landing"], auth=[], summary="Recommend available tasks by category and duration",
                   request=LandingRecommendationInputSerializer,
                   responses=LandingRecommendationOutputSerializer)
    def post(self, request):
        query = LandingRecommendationInputSerializer(data=request.data)
        query.is_valid(raise_exception=True)
        values = query.validated_data
        category = values["category"]
        # Task currently has no execution-mode attribute. Do not claim a match
        # for REMOTE/IN_PERSON based solely on a geographic location.
        supported = values["mode"] == "ANY"
        tasks = []
        if supported:
            queryset = self.filter_category(
                self.discoverable_queryset(), category.pk,
                include_subcategories=values["include_subcategories"],
            )
            tasks = list(queryset.filter(
                estimated_duration_minutes__lte=values["duration_minutes"],
            ).order_by("-published_at", "task_id")[:6])
        if not supported:
            reason = "EXECUTION_MODE_NOT_AVAILABLE"
        elif tasks:
            reason = "CATEGORY_AND_DURATION_MATCH"
        else:
            reason = "NO_MATCHING_TASKS"
        return Response(LandingRecommendationOutputSerializer({
            "category": category, "tasks": tasks, "mode_supported": supported, "reason": reason,
        }).data)
