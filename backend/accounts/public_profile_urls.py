from django.urls import path

from .public_profile_views import PublicWorkerProfileListView, PublicWorkerProfileView


urlpatterns = [
    path("", PublicWorkerProfileListView.as_view(), name="public-worker-list"),
    path(
        "<uuid:profile_id>/",
        PublicWorkerProfileView.as_view(),
        name="public-worker-profile",
    ),
]
