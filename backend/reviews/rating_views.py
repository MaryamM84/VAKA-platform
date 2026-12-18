"""HTTP endpoints for submitting ratings and reading user reviews."""
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User
from .metrics import get_user_rating_metrics
from tasks.pagination import TaskDiscoveryPagination

from .models import Rating, RatingReviewerRole
from .rating_services import create_task_rating, get_rating_eligibility
from .serializers import (
    RatingEligibilitySerializer,
    RatingInputSerializer,
    RatingListResponseSerializer,
    RatingReadSerializer,
)


class TaskRatingEligibilityView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Ratings & Reviews"],
        operation_id="task_rating_eligibility",
        summary="Check whether the current task party can submit a rating",
        description=(
            "Returns the eligible reviewer role, the other task party, and any "
            "existing rating. A rating can be submitted only after the task is "
            "COMPLETED. The reviewer and reviewee are derived by the server."
        ),
        responses={
            200: RatingEligibilitySerializer,
            401: OpenApiResponse(description="Authentication required."),
            403: OpenApiResponse(description="Only the employer or accepted executor can access this task rating."),
            404: OpenApiResponse(description="Task not found."),
        },
    )
    def get(self, request, task_id):
        payload = get_rating_eligibility(
            task_id=task_id,
            actor=request.user,
        )
        return Response(
            RatingEligibilitySerializer(
                payload,
                context={"request": request},
            ).data
        )


class TaskRatingCreateView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Ratings & Reviews"],
        operation_id="task_rating_create",
        summary="Submit an immutable rating for a completed task",
        description=(
            "The authenticated employer rates the accepted executor, or the "
            "accepted executor rates the employer. Only score (1-5) and an "
            "optional comment are accepted. Each side can submit once per task. "
            "Ratings cannot be edited or deleted after submission."
        ),
        request=RatingInputSerializer,
        responses={
            201: RatingReadSerializer,
            400: OpenApiResponse(description="Invalid score, comment or unexpected field."),
            401: OpenApiResponse(description="Authentication required."),
            403: OpenApiResponse(description="Only the employer or accepted executor can rate this task."),
            404: OpenApiResponse(description="Task not found."),
            409: OpenApiResponse(description="Task is not completed or this side has already rated."),
        },
    )
    def post(self, request, task_id):
        serializer = RatingInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        rating = create_task_rating(
            task_id=task_id,
            actor=request.user,
            **serializer.validated_data,
        )
        rating = Rating.objects.select_related(
            "task",
            "reviewer",
            "reviewee",
        ).get(pk=rating.pk)
        response = Response(
            RatingReadSerializer(
                rating,
                context={"request": request},
            ).data,
            status=status.HTTP_201_CREATED,
        )
        response["Cache-Control"] = "private, no-store"
        return response


class UserReviewsListView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(
        tags=["Ratings & Reviews"],
        operation_id="user_reviews_list",
        summary="List visible reviews received by a user",
        description=(
            "Returns public reviews for an active, phone-verified user, newest "
            "first. Hidden reviews are excluded from both the list and the "
            "average/count summary. The reviewer role can be used as an optional filter."
        ),
        parameters=[
            OpenApiParameter(
                name="reviewer_role",
                type=str,
                enum=[role.value for role in RatingReviewerRole],
                required=False,
                location=OpenApiParameter.QUERY,
            ),
            OpenApiParameter(name="page", type=int, required=False, location=OpenApiParameter.QUERY),
            OpenApiParameter(name="page_size", type=int, required=False, location=OpenApiParameter.QUERY),
        ],
        auth=[],
        responses={
            200: RatingListResponseSerializer,
            404: OpenApiResponse(description="User not found or not publicly available."),
        },
    )
    def get(self, request, user_id):
        user = get_object_or_404(
            User.objects.filter(
                account_status=User.AccountStatus.ACTIVE,
                phone_verified_at__isnull=False,
            ),
            pk=user_id,
        )
        queryset = Rating.objects.filter(
            reviewee=user,
            is_visible=True,
        ).select_related(
            "task",
            "reviewer",
            "reviewee",
        ).order_by("-created_at", "-rating_id")

        role_filter = request.query_params.get("reviewer_role")
        if role_filter:
            if role_filter not in RatingReviewerRole.values:
                raise ValidationError({
                    "reviewer_role": "Unsupported reviewer role."
                })
            queryset = queryset.filter(reviewer_role=role_filter)

        paginator = TaskDiscoveryPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        response = paginator.get_paginated_response(
            RatingReadSerializer(
                page,
                many=True,
                context={"request": request},
            ).data,
        )
        metrics = get_user_rating_metrics(
            user=user,
            reviewer_role=role_filter or None,
        )
        response.data["average_rating"] = metrics["average_rating"]
        response.data["rating_count"] = metrics["rating_count"]
        response["Cache-Control"] = "public, max-age=0, must-revalidate"
        return response
