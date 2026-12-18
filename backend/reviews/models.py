"""Persistent dispute cases, private evidence and append-only case history."""
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from tasks.fields import CurrencyCodeField
from .dispute_lifecycle import DisputeStatus


DISPUTE_STATUS_CHOICES = tuple(
    (state.value, state.value.replace("_", " ").title())
    for state in DisputeStatus
)


class DisputeDecision(models.TextChoices):
    FULL_RELEASE = "FULL_RELEASE", "Full release to executor"
    FULL_REFUND = "FULL_REFUND", "Full refund to employer"
    PARTIAL_SETTLEMENT = "PARTIAL_SETTLEMENT", "Partial settlement"


class DisputeReason(models.TextChoices):
    QUALITY = "QUALITY", "Quality not as agreed"
    INCOMPLETE = "INCOMPLETE", "Incomplete delivery"
    LATE_DELIVERY = "LATE_DELIVERY", "Late delivery"
    NOT_AS_DESCRIBED = "NOT_AS_DESCRIBED", "Not as described"
    COMMUNICATION = "COMMUNICATION", "Communication issue"
    OTHER = "OTHER", "Other"


class Dispute(models.Model):
    dispute_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    task = models.OneToOneField(
        "tasks.Task", on_delete=models.PROTECT, related_name="dispute",
    )
    escrow_reservation = models.OneToOneField(
        "payments.EscrowReservation", on_delete=models.PROTECT,
        related_name="dispute",
    )
    opened_by_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="opened_disputes",
    )
    subject = models.CharField(max_length=180)
    reason_code = models.CharField(max_length=32, choices=DisputeReason.choices)
    description = models.TextField()
    status = models.CharField(
        max_length=16, choices=DISPUTE_STATUS_CHOICES,
        default=DisputeStatus.OPEN.value,
    )
    decision = models.CharField(
        max_length=24, choices=DisputeDecision.choices, null=True, blank=True,
    )
    release_amount = models.BigIntegerField(default=0)
    refund_amount = models.BigIntegerField(default=0)
    currency_code = CurrencyCodeField(default="IRR")
    decision_reason = models.TextField(blank=True, default="")
    decided_by_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        null=True, blank=True, related_name="decided_disputes",
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    lock_operation_reference = models.UUIDField(
        default=uuid.uuid4, unique=True, editable=False,
    )
    decision_operation_reference = models.UUIDField(
        null=True, blank=True, unique=True, editable=False,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "disputes"
        ordering = ["-created_at", "-dispute_id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=[value for value, _label in DISPUTE_STATUS_CHOICES]),
                name="ck_dispute_status_valid",
            ),
            models.CheckConstraint(
                condition=Q(decision__isnull=True)
                | Q(decision__in=DisputeDecision.values),
                name="ck_dispute_decision_valid",
            ),
            models.CheckConstraint(
                condition=Q(release_amount__gte=0) & Q(refund_amount__gte=0),
                name="ck_dispute_amounts_nonneg",
            ),
            models.CheckConstraint(
                condition=Q(status__in=[DisputeStatus.OPEN.value, DisputeStatus.UNDER_REVIEW.value])
                | Q(
                    decision__isnull=False,
                    decided_by_user__isnull=False,
                    decided_at__isnull=False,
                    decision_operation_reference__isnull=False,
                ) & ~Q(decision_reason=""),
                name="ck_dispute_decision_audit",
            ),
            models.CheckConstraint(
                condition=Q(status=DisputeStatus.CLOSED.value, closed_at__isnull=False)
                | (~Q(status=DisputeStatus.CLOSED.value) & Q(closed_at__isnull=True)),
                name="ck_dispute_closed_timestamp",
            ),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.task_id and self.escrow_reservation_id:
            if self.escrow_reservation.task_id != self.task_id:
                errors["escrow_reservation"] = "The escrow reservation must belong to this task."
            if self.currency_code != self.escrow_reservation.currency_code:
                errors["currency_code"] = "Dispute currency must match its escrow reservation."
        if self.status in (DisputeStatus.DECIDED.value, DisputeStatus.CLOSED.value):
            if (
                self.decision is None or self.decided_by_user_id is None
                or self.decided_at is None or not self.decision_reason.strip()
            ):
                errors["decision"] = "A resolved dispute requires a recorded referee decision and reason."
        if errors:
            raise ValidationError(errors)


class DisputeStatusHistory(models.Model):
    history_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    dispute = models.ForeignKey(
        Dispute, on_delete=models.PROTECT, related_name="status_history",
    )
    from_status = models.CharField(
        max_length=16, choices=DISPUTE_STATUS_CHOICES, null=True, blank=True,
    )
    to_status = models.CharField(max_length=16, choices=DISPUTE_STATUS_CHOICES)
    changed_by_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        null=True, blank=True, related_name="dispute_status_changes",
    )
    reason = models.TextField()
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "dispute_status_history"
        ordering = ["created_at", "history_id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(to_status__in=[value for value, _label in DISPUTE_STATUS_CHOICES]),
                name="ck_dispute_history_to_valid",
            ),
            models.CheckConstraint(
                condition=Q(from_status__isnull=True)
                | Q(from_status__in=[value for value, _label in DISPUTE_STATUS_CHOICES]),
                name="ck_dispute_history_from_valid",
            ),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Dispute history records are immutable.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Dispute history records cannot be deleted.")


class DisputeEvidence(models.Model):
    evidence_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    dispute = models.ForeignKey(
        Dispute, on_delete=models.PROTECT, related_name="evidence",
    )
    uploaded_by_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="uploaded_dispute_evidence",
    )
    storage_key = models.CharField(max_length=512, unique=True)
    file_name = models.CharField(max_length=255)
    mime_type = models.CharField(max_length=32)
    size_bytes = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "dispute_evidence"
        ordering = ["created_at", "evidence_id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(size_bytes__gt=0),
                name="ck_dispute_evidence_size",
            ),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Dispute evidence records are immutable.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Dispute evidence records cannot be deleted.")


class RatingReviewerRole(models.TextChoices):
    EMPLOYER = "EMPLOYER", "Employer"
    EXECUTOR = "EXECUTOR", "Executor"


class Rating(models.Model):
    """Immutable, task-scoped feedback from one task party to the other."""

    rating_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    task = models.ForeignKey(
        "tasks.Task",
        on_delete=models.PROTECT,
        related_name="ratings",
    )
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="given_ratings",
    )
    reviewee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="received_ratings",
    )
    reviewer_role = models.CharField(
        max_length=16,
        choices=RatingReviewerRole.choices,
    )
    score = models.PositiveSmallIntegerField()
    comment = models.TextField(blank=True, default="", max_length=2000)
    is_visible = models.BooleanField(default=True)
    moderated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="moderated_ratings",
    )
    moderated_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "ratings"
        ordering = ["-created_at", "-rating_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["task", "reviewer_role"],
                name="uq_rating_task_reviewer_role",
            ),
            models.CheckConstraint(
                condition=Q(score__gte=1) & Q(score__lte=5),
                name="ck_rating_score_1_5",
            ),
            models.CheckConstraint(
                condition=~Q(reviewer_id=models.F("reviewee_id")),
                name="ck_rating_not_self",
            ),
        ]
        indexes = [
            models.Index(
                fields=["reviewee", "is_visible", "-created_at"],
                name="rating_reviewee_visible_idx",
            ),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Ratings are immutable after submission.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Ratings cannot be deleted.")

    def __str__(self):
        return f"{self.score}/5 for {self.reviewee_id} on {self.task_id}"
