from offers.models import Bid, BidStatus
from tasks.choices import TaskStatus
from reviews.metrics import get_user_rating_metrics
from reviews.models import RatingReviewerRole


ACTIVE_EXECUTOR_TASK_STATUSES = (
    TaskStatus.ASSIGNED,
    TaskStatus.IN_PROGRESS,
    TaskStatus.SUBMITTED,
    TaskStatus.APPROVED,
    TaskStatus.DISPUTED,
    TaskStatus.CANCELLATION_REVIEW,
)


def get_executor_profile_metrics(*, profile=None, user=None):
    if profile is not None:
        user = profile.user

    rating_metrics = get_user_rating_metrics(
        user=user,
        reviewer_role=(
            RatingReviewerRole.EMPLOYER if profile is not None else None
        ),
    )

    if profile is None:
        return {
            "completed_tasks_count": 0,
            "active_tasks_count": 0,
            **rating_metrics,
        }

    completed_tasks_count = (
        Bid.objects.filter(
            executor_profile=profile,
            status=BidStatus.ACCEPTED,
            task__status=TaskStatus.COMPLETED,
        )
        .values("task_id")
        .distinct()
        .count()
    )
    active_tasks_count = (
        Bid.objects.filter(
            executor_profile=profile,
            status=BidStatus.ACCEPTED,
            task__status__in=ACTIVE_EXECUTOR_TASK_STATUSES,
        )
        .values("task_id")
        .distinct()
        .count()
    )

    return {
        "completed_tasks_count": completed_tasks_count,
        "active_tasks_count": active_tasks_count,
        **rating_metrics,
    }
