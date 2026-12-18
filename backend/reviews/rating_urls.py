from django.urls import path

from .rating_views import (
    TaskRatingCreateView,
    TaskRatingEligibilityView,
    UserReviewsListView,
)


urlpatterns = [
    path(
        "tasks/<uuid:task_id>/ratings/",
        TaskRatingCreateView.as_view(),
        name="task-rating-create",
    ),
    path(
        "tasks/<uuid:task_id>/rating-eligibility/",
        TaskRatingEligibilityView.as_view(),
        name="task-rating-eligibility",
    ),
    path(
        "users/<uuid:user_id>/reviews/",
        UserReviewsListView.as_view(),
        name="user-reviews-list",
    ),
]
