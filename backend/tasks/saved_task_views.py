from django.db.models import Prefetch
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import serializers, status
from rest_framework.generics import ListAPIView
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import SavedTask
from .pagination import TaskDiscoveryPagination
from .serializers import TaskDiscoverySerializer
from .views import TaskDiscoveryQueryMixin


class IsActiveAccount(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_active)


class SavedTaskSerializer(serializers.Serializer):
    task_id = serializers.UUIDField(read_only=True)
    saved_at = serializers.DateTimeField(source="created_at", read_only=True)
    task = TaskDiscoverySerializer(read_only=True)


@extend_schema_view(get=extend_schema(
    tags=["Saved Tasks"], summary="List my currently discoverable saved tasks",
    responses=SavedTaskSerializer(many=True),
))
class SavedTaskListView(TaskDiscoveryQueryMixin, ListAPIView):
    permission_classes = [IsActiveAccount]
    serializer_class = SavedTaskSerializer
    pagination_class = TaskDiscoveryPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return SavedTask.objects.none()
        public = self.discoverable_queryset()
        return SavedTask.objects.filter(
            user=self.request.user, task_id__in=public.values("pk"),
        ).prefetch_related(Prefetch("task", queryset=public)).order_by("-created_at", "-pk")


class SavedTaskDetailView(TaskDiscoveryQueryMixin, APIView):
    permission_classes = [IsActiveAccount]

    @extend_schema(tags=["Saved Tasks"], summary="Save an available task (idempotent)",
                   request=None, responses={200: SavedTaskSerializer, 404: OpenApiResponse(description="Task unavailable")})
    def put(self, request, task_id):
        task = get_object_or_404(self.discoverable_queryset(), pk=task_id)
        bookmark, _ = SavedTask.objects.get_or_create(user=request.user, task=task)
        # Reuse the already loaded public task rather than refetching locations.
        bookmark.task = task
        return Response(SavedTaskSerializer(bookmark).data)

    @extend_schema(tags=["Saved Tasks"], summary="Remove my bookmark (idempotent)",
                   responses={204: None})
    def delete(self, request, task_id):
        SavedTask.objects.filter(user=request.user, task_id=task_id).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
