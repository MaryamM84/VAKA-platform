from django.urls import include, path

from .views import (
    ArbiterDisputeCloseView,
    ArbiterDisputeDecisionView,
    ArbiterDisputeDetailView,
    ArbiterDisputeListView,
    ArbiterDisputeStartReviewView,
    DisputeEvidenceDownloadView,
    MyDisputeListView,
    TaskDisputeDetailView,
    TaskDisputeEvidenceView,
    TaskDisputeListCreateView,
)

urlpatterns = [
    path("", include("reviews.rating_urls")),
    path("disputes/mine/", MyDisputeListView.as_view(), name="my-disputes"),
    path("tasks/<uuid:task_id>/disputes/", TaskDisputeListCreateView.as_view(), name="task-dispute-list-create"),
    path(
        "tasks/<uuid:task_id>/disputes/<uuid:dispute_id>/",
        TaskDisputeDetailView.as_view(),
        name="task-dispute-detail",
    ),
    path(
        "tasks/<uuid:task_id>/disputes/<uuid:dispute_id>/evidence/",
        TaskDisputeEvidenceView.as_view(),
        name="task-dispute-evidence",
    ),
    path(
        "tasks/<uuid:task_id>/disputes/<uuid:dispute_id>/evidence/<uuid:evidence_id>/",
        DisputeEvidenceDownloadView.as_view(),
        name="dispute-evidence-download",
    ),
    path("arbiter/disputes/", ArbiterDisputeListView.as_view(), name="arbiter-dispute-list"),
    path(
        "arbiter/disputes/<uuid:dispute_id>/",
        ArbiterDisputeDetailView.as_view(),
        name="arbiter-dispute-detail",
    ),
    path(
        "arbiter/disputes/<uuid:dispute_id>/start-review/",
        ArbiterDisputeStartReviewView.as_view(),
        name="arbiter-dispute-start-review",
    ),
    path(
        "arbiter/disputes/<uuid:dispute_id>/decision/",
        ArbiterDisputeDecisionView.as_view(),
        name="arbiter-dispute-decision",
    ),
    path(
        "arbiter/disputes/<uuid:dispute_id>/close/",
        ArbiterDisputeCloseView.as_view(),
        name="arbiter-dispute-close",
    ),
]
