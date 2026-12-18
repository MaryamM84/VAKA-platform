from django.db.models import Avg, Count, Q
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import serializers
from rest_framework import status
from rest_framework.generics import ListAPIView, RetrieveAPIView
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from offers.models import BidStatus
from tasks.choices import TaskStatus
from tasks.pagination import TaskDiscoveryPagination
from .models import ExecutorProfile, User
from .profile_metrics import ACTIVE_EXECUTOR_TASK_STATUSES
from .public_profile_serializers import PublicWorkerProfileSerializer
from reviews.models import RatingReviewerRole


def public_worker_queryset():
    """Single visibility policy for list, detail and landing statistics."""
    return ExecutorProfile.objects.filter(
        verification_status=ExecutorProfile.VerificationStatus.APPROVED,
        profile_status="ACTIVE",
        user__account_status=User.AccountStatus.ACTIVE,
        user__phone_verified_at__isnull=False,
    )


def public_worker_details_queryset():
    accepted = Q(bids__status=BidStatus.ACCEPTED)
    return public_worker_queryset().select_related("user").prefetch_related(
        "worker_skills__skill"
    ).annotate(
        public_completed_count=Count(
            "bids__task", filter=accepted & Q(bids__task__status=TaskStatus.COMPLETED),
            distinct=True,
        ),
        public_active_count=Count(
            "bids__task", filter=accepted & Q(bids__task__status__in=ACTIVE_EXECUTOR_TASK_STATUSES),
            distinct=True,
        ),
        public_average_rating=Avg(
            "user__received_ratings__score",
            filter=Q(
                user__received_ratings__is_visible=True,
                user__received_ratings__reviewer_role=RatingReviewerRole.EMPLOYER,
            ),
        ),
        public_rating_count=Count(
            "user__received_ratings",
            filter=Q(
                user__received_ratings__is_visible=True,
                user__received_ratings__reviewer_role=RatingReviewerRole.EMPLOYER,
            ),
            distinct=True,
        ),
    )


class PublicWorkerListQuerySerializer(serializers.Serializer):
    search = serializers.CharField(required=False, allow_blank=True, max_length=160)
    city = serializers.CharField(required=False, allow_blank=True, max_length=120)
    skill_id = serializers.UUIDField(required=False)


@extend_schema_view(get=extend_schema(
    tags=["Public Worker Profiles"], auth=[],
    summary="List public workers", parameters=[PublicWorkerListQuerySerializer],
    responses=PublicWorkerProfileSerializer(many=True),
))
class PublicWorkerProfileListView(ListAPIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    serializer_class = PublicWorkerProfileSerializer
    pagination_class = TaskDiscoveryPagination

    def get_queryset(self):
        query = PublicWorkerListQuerySerializer(data=self.request.query_params)
        query.is_valid(raise_exception=True)
        values = query.validated_data
        queryset = public_worker_details_queryset()
        if values.get("search"):
            search = values["search"]
            queryset = queryset.filter(Q(user__full_name__icontains=search) | Q(bio__icontains=search))
        if values.get("city"):
            queryset = queryset.filter(service_area_city__icontains=values["city"])
        if values.get("skill_id"):
            queryset = queryset.filter(worker_skills__skill_id=values["skill_id"])
        return queryset.order_by("-created_at", "executor_profile_id")


class PublicWorkerProfileView(RetrieveAPIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    serializer_class = PublicWorkerProfileSerializer
    lookup_field = "executor_profile_id"
    lookup_url_kwarg = "profile_id"

    def get_queryset(self):
        return public_worker_details_queryset()

    @extend_schema(
        tags=["Public Worker Profiles"],
        auth=[],
        summary="Get a public worker profile",
        description=(
            "Returns an active, approved executor profile. Phone numbers, "
            "email addresses and private verification documents are not exposed. "
            "province and city represent the executor's configured service area. "
            "Average rating and rating count include visible task reviews only."
        ),
        responses={
            200: PublicWorkerProfileSerializer,
            404: OpenApiResponse(description="Public worker profile not found."),
        },
    )
    def retrieve(self, request, *args, **kwargs):
        profile = self.get_object()
        serializer = self.get_serializer(
            profile,
            context={"request": request},
        )
        return Response(serializer.data, status=status.HTTP_200_OK)
