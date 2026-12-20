from django.db import transaction
from django.db.models import QuerySet
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication

from .models import Notification, NotificationType
from .pagination import NotificationPagination
from .serializers import (
    NotificationListResponseSerializer,
    NotificationMarkAllReadResponseSerializer,
    NotificationMarkReadResponseSerializer,
    NotificationSerializer,
    NotificationUnreadCountSerializer,
)


class NotificationListView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    serializer_class = NotificationSerializer

    @extend_schema(
        tags=["Notifications"],
        operation_id="notifications_list",
        summary="List notifications for the authenticated user",
        parameters=[
            OpenApiParameter(
                name="page", type=int, location=OpenApiParameter.QUERY,
                description="Page number (starts at 1).",
            ),
            OpenApiParameter(
                name="page_size", type=int, location=OpenApiParameter.QUERY,
                description="Page size (1–50; default 20).",
            ),
            OpenApiParameter(
                name="is_read", type=bool, location=OpenApiParameter.QUERY,
                description="Filter by read status. Omit to include both states.",
            ),
            OpenApiParameter(
                name="type", type=str, location=OpenApiParameter.QUERY,
                enum=list(NotificationType.values),
                description="Filter by notification type.",
            ),
        ],
        responses={
            200: NotificationListResponseSerializer,
            401: OpenApiResponse(description="Authentication required."),
        },
    )
    def get(self, request):
        queryset = self.get_queryset()
        paginator = NotificationPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        serializer = self.serializer_class(
            page, many=True, context={"request": request},
        )
        return paginator.get_paginated_response(serializer.data)

    def get_queryset(self) -> QuerySet:
        queryset = Notification.objects.filter(
            recipient_user_id=self.request.user.pk,
        )

        is_read = self.request.query_params.get("is_read")
        if is_read is not None:
            normalized = is_read.strip().lower()
            if normalized not in {"true", "false"}:
                raise ValidationError({"is_read": "Use true or false."})
            queryset = queryset.filter(is_read=(normalized == "true"))

        notification_type = self.request.query_params.get("type")
        if notification_type:
            if notification_type not in NotificationType.values:
                raise ValidationError({"type": "Unknown notification type."})
            queryset = queryset.filter(notification_type=notification_type)

        return queryset.order_by("-created_at", "-notification_id")


class NotificationUnreadCountView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Notifications"],
        operation_id="notifications_unread_count",
        summary="Get unread notification count",
        responses={
            200: NotificationUnreadCountSerializer,
            401: OpenApiResponse(description="Authentication required."),
        },
    )
    def get(self, request):
        count = Notification.objects.filter(
            recipient_user_id=request.user.pk,
            is_read=False,
        ).count()
        return Response({"unread_count": count}, status=status.HTTP_200_OK)


class NotificationMarkReadView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Notifications"],
        operation_id="notifications_mark_read",
        summary="Mark one owned notification as read",
        request=None,
        responses={
            200: NotificationMarkReadResponseSerializer,
            401: OpenApiResponse(description="Authentication required."),
            404: OpenApiResponse(description="Notification not found."),
        },
    )
    @transaction.atomic
    def patch(self, request, notification_id):
        notification = get_object_or_404(
            Notification.objects.select_for_update(),
            notification_id=notification_id,
            recipient_user_id=request.user.pk,
        )
        notification.mark_read()
        unread_count = Notification.objects.filter(
            recipient_user_id=request.user.pk,
            is_read=False,
        ).count()
        return Response({
            "notification_id": notification.notification_id,
            "is_read": notification.is_read,
            "read_at": notification.read_at,
            "unread_count": unread_count,
        }, status=status.HTTP_200_OK)


class NotificationMarkAllReadView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Notifications"],
        operation_id="notifications_mark_all_read",
        summary="Mark all notifications of the authenticated user as read",
        request=None,
        responses={
            200: NotificationMarkAllReadResponseSerializer,
            401: OpenApiResponse(description="Authentication required."),
        },
    )
    @transaction.atomic
    def post(self, request):
        now = timezone.now()
        updated_count = Notification.objects.filter(
            recipient_user_id=request.user.pk,
            is_read=False,
        ).update(is_read=True, read_at=now)
        unread_count = Notification.objects.filter(
            recipient_user_id=request.user.pk,
            is_read=False,
        ).count()
        return Response({
            "updated_count": updated_count,
            "unread_count": unread_count,
        }, status=status.HTTP_200_OK)
