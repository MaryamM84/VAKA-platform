"""Business rules for task ratings and review eligibility."""
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import APIException, PermissionDenied

from offers.models import Bid, BidStatus
from tasks.choices import TaskStatus
from tasks.models import Task

from .models import Rating, RatingReviewerRole


class RatingConflict(APIException):
    status_code = 409
    default_detail = "The task is not currently eligible for a rating."
    default_code = "rating_conflict"


def _task_for_rating(*, task_id, lock=False):
    queryset = Task.objects.select_related("employer_user")
    if lock:
        queryset = queryset.select_for_update()
    return get_object_or_404(
        queryset.filter(deleted_at__isnull=True),
        pk=task_id,
    )


def _accepted_bid(*, task, lock=False):
    queryset = Bid.objects.select_related(
        "executor_profile",
        "executor_profile__user",
    )
    if lock:
        queryset = queryset.select_for_update()
    return queryset.filter(
        task_id=task.pk,
        status=BidStatus.ACCEPTED,
    ).first()


def _resolve_parties(*, task, accepted_bid, actor):
    if accepted_bid is None:
        return None, None

    executor = accepted_bid.executor_profile.user
    if actor.pk == task.employer_user_id:
        return RatingReviewerRole.EMPLOYER, executor
    if actor.pk == executor.pk:
        return RatingReviewerRole.EXECUTOR, task.employer_user

    raise PermissionDenied("Only the employer or accepted executor can rate this task.")


def get_rating_eligibility(*, task_id, actor):
    task = _task_for_rating(task_id=task_id)
    accepted_bid = _accepted_bid(task=task)
    reviewer_role, reviewee = _resolve_parties(
        task=task,
        accepted_bid=accepted_bid,
        actor=actor,
    )

    if accepted_bid is None:
        if actor.pk != task.employer_user_id:
            raise PermissionDenied(
                "Only the employer or accepted executor can rate this task."
            )
        return {
            "task_id": task.pk,
            "task_status": task.status,
            "can_rate": False,
            "reason": "NO_ACCEPTED_EXECUTOR",
            "reviewer_role": None,
            "target_user": None,
            "existing_rating": None,
        }

    existing = Rating.objects.filter(
        task=task,
        reviewer_role=reviewer_role,
    ).first()

    if task.status != TaskStatus.COMPLETED:
        reason = "TASK_NOT_COMPLETED"
    elif existing is not None:
        reason = "ALREADY_RATED"
    else:
        reason = None

    return {
        "task_id": task.pk,
        "task_status": task.status,
        "can_rate": reason is None,
        "reason": reason,
        "reviewer_role": reviewer_role,
        "target_user": reviewee,
        "existing_rating": existing,
    }


@transaction.atomic
def create_task_rating(*, task_id, actor, score, comment=""):
    """Create one immutable rating per task party after task completion."""
    task = _task_for_rating(task_id=task_id, lock=True)
    accepted_bid = _accepted_bid(task=task, lock=True)

    if accepted_bid is None:
        if actor.pk != task.employer_user_id:
            raise PermissionDenied(
                "Only the employer or accepted executor can rate this task."
            )
        raise RatingConflict("This task has no accepted executor to rate.")

    reviewer_role, reviewee = _resolve_parties(
        task=task,
        accepted_bid=accepted_bid,
        actor=actor,
    )

    if task.status != TaskStatus.COMPLETED:
        raise RatingConflict("Ratings can only be submitted after task completion.")

    if Rating.objects.filter(task=task, reviewer_role=reviewer_role).exists():
        raise RatingConflict("You have already submitted a rating for this task.")

    try:
        # Keep the database uniqueness constraint authoritative under races.
        with transaction.atomic():
            rating = Rating.objects.create(
                task=task,
                reviewer=actor,
                reviewee=reviewee,
                reviewer_role=reviewer_role,
                score=score,
                comment=comment,
            )
            from notifications.services import notify_rating_received
            notify_rating_received(
                recipient=reviewee,
                reviewer=actor,
                rating=rating,
            )
            return rating
    except IntegrityError as exc:
        raise RatingConflict(
            "You have already submitted a rating for this task."
        ) from exc
