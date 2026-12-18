"""Shared public rating aggregates.

Only visible ratings contribute to profile averages and counts. An account with
no visible ratings has a numeric average of 0.0 and a count of 0.
"""
from django.db.models import Avg, Count

from .models import Rating, RatingReviewerRole


def get_user_rating_metrics(*, user, reviewer_role=None):
    if user is None:
        return {"average_rating": 0.0, "rating_count": 0}

    queryset = Rating.objects.filter(
        reviewee_id=user.pk,
        is_visible=True,
    )
    if reviewer_role is not None:
        queryset = queryset.filter(reviewer_role=reviewer_role)

    aggregate = queryset.aggregate(
        average=Avg("score"),
        count=Count("rating_id"),
    )
    average = aggregate["average"]
    return {
        "average_rating": round(float(average), 2) if average is not None else 0.0,
        "rating_count": int(aggregate["count"] or 0),
    }
