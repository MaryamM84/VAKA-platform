"""Persistent in-app notifications for VAKA users."""

import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone


class NotificationType(models.TextChoices):
    BID_RECEIVED = "BID_RECEIVED", "New bid received"
    BID_UPDATED = "BID_UPDATED", "Bid updated"
    BID_WITHDRAWN = "BID_WITHDRAWN", "Bid withdrawn"
    BID_ACCEPTED = "BID_ACCEPTED", "Bid accepted"
    BID_REJECTED = "BID_REJECTED", "Bid rejected"
    BID_NOT_SELECTED = "BID_NOT_SELECTED", "Another bid was selected"

    TASK_STARTED = "TASK_STARTED", "Task started"
    TASK_PROGRESS = "TASK_PROGRESS", "Task progress updated"
    TASK_SUBMITTED = "TASK_SUBMITTED", "Delivery submitted"
    TASK_REMINDER = "TASK_REMINDER", "Upcoming task reminder"
    TASK_CANCELLATION_REQUESTED = "TASK_CANCELLATION_REQUESTED", "Task cancellation requested"
    TASK_CANCELLATION_RESOLVED = "TASK_CANCELLATION_RESOLVED", "Task cancellation resolved"
    TASK_CANCELLED = "TASK_CANCELLED", "Task cancelled"
    TASK_EXPIRED = "TASK_EXPIRED", "Task expired"
    TASK_COMPLETED = "TASK_COMPLETED", "Task completed"

    WALLET_TRANSACTION = "WALLET_TRANSACTION", "Wallet transaction"
    EXPENSE_CLAIM_SUBMITTED = "EXPENSE_CLAIM_SUBMITTED", "Expense claim submitted"
    EXPENSE_CLAIM_APPROVED = "EXPENSE_CLAIM_APPROVED", "Expense claim approved"
    EXPENSE_CLAIM_REJECTED = "EXPENSE_CLAIM_REJECTED", "Expense claim rejected"

    DISPUTE_OPENED = "DISPUTE_OPENED", "Dispute opened"
    DISPUTE_DECIDED = "DISPUTE_DECIDED", "Dispute decided"

    RATING_RECEIVED = "RATING_RECEIVED", "New rating received"
    WORKER_VERIFICATION_SUBMITTED = "WORKER_VERIFICATION_SUBMITTED", "Worker verification submitted"
    WORKER_VERIFICATION_APPROVED = "WORKER_VERIFICATION_APPROVED", "Worker verification approved"
    WORKER_VERIFICATION_REJECTED = "WORKER_VERIFICATION_REJECTED", "Worker verification rejected"

    SYSTEM = "SYSTEM", "System notification"


class NotificationEntityType(models.TextChoices):
    TASK = "TASK", "Task"
    BID = "BID", "Bid"
    WALLET_TRANSACTION = "WALLET_TRANSACTION", "Wallet transaction"
    EXPENSE_CLAIM = "EXPENSE_CLAIM", "Expense claim"
    DISPUTE = "DISPUTE", "Dispute"
    RATING = "RATING", "Rating"
    PROFILE = "PROFILE", "Profile"
    SYSTEM = "SYSTEM", "System"


class Notification(models.Model):
    """One durable notification owned by exactly one recipient."""

    notification_id = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False,
    )
    recipient_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="received_notifications",
    )
    actor_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="triggered_notifications",
    )
    notification_type = models.CharField(
        max_length=48,
        choices=NotificationType.choices,
    )
    title = models.CharField(max_length=160)
    message = models.CharField(max_length=500)
    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)
    requires_action = models.BooleanField(default=False)
    entity_type = models.CharField(
        max_length=24,
        choices=NotificationEntityType.choices,
        default=NotificationEntityType.SYSTEM,
    )
    entity_id = models.CharField(max_length=64, blank=True, default="")
    metadata = models.JSONField(default=dict, blank=True)
    # A stable business-event key prevents duplicate notifications on retries.
    event_key = models.CharField(max_length=180, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "notifications"
        ordering = ["-created_at", "-notification_id"]
        indexes = [
            models.Index(
                fields=["recipient_user", "is_read", "-created_at"],
                name="notif_rec_read_created_idx",
            ),
            models.Index(
                fields=["recipient_user", "-created_at"],
                name="notif_rec_created_idx",
            ),
            models.Index(
                fields=["recipient_user", "requires_action", "-created_at"],
                name="notif_rec_action_created_idx",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["recipient_user", "event_key"],
                condition=Q(event_key__isnull=False) & ~Q(event_key=""),
                name="uq_notif_recipient_event",
            ),
            models.CheckConstraint(
                condition=(
                    Q(is_read=True, read_at__isnull=False)
                    | Q(is_read=False, read_at__isnull=True)
                ),
                name="ck_notification_read_timestamp",
            ),
        ]

    def mark_read(self):
        """Mark as read once; repeated calls preserve the original read_at."""
        if not self.is_read:
            self.is_read = True
            self.read_at = timezone.now()
            self.save(update_fields=["is_read", "read_at"])
        return self

    def __str__(self):
        return f"{self.notification_type} -> {self.recipient_user_id}"
