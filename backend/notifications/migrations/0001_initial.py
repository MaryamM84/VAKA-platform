# Generated for the VAKA in-app notification center.
import uuid

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
from django.db.models import Q


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Notification",
            fields=[
                ("notification_id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("notification_type", models.CharField(choices=[
                    ("BID_RECEIVED", "New bid received"),
                    ("BID_UPDATED", "Bid updated"),
                    ("BID_WITHDRAWN", "Bid withdrawn"),
                    ("BID_ACCEPTED", "Bid accepted"),
                    ("BID_REJECTED", "Bid rejected"),
                    ("BID_NOT_SELECTED", "Another bid was selected"),
                    ("TASK_STARTED", "Task started"),
                    ("TASK_PROGRESS", "Task progress updated"),
                    ("TASK_SUBMITTED", "Delivery submitted"),
                    ("TASK_REMINDER", "Upcoming task reminder"),
                    ("TASK_CANCELLATION_REQUESTED", "Task cancellation requested"),
                    ("TASK_CANCELLATION_RESOLVED", "Task cancellation resolved"),
                    ("TASK_CANCELLED", "Task cancelled"),
                    ("TASK_EXPIRED", "Task expired"),
                    ("TASK_COMPLETED", "Task completed"),
                    ("WALLET_TRANSACTION", "Wallet transaction"),
                    ("EXPENSE_CLAIM_SUBMITTED", "Expense claim submitted"),
                    ("EXPENSE_CLAIM_APPROVED", "Expense claim approved"),
                    ("EXPENSE_CLAIM_REJECTED", "Expense claim rejected"),
                    ("DISPUTE_OPENED", "Dispute opened"),
                    ("DISPUTE_DECIDED", "Dispute decided"),
                    ("RATING_RECEIVED", "New rating received"),
                    ("WORKER_VERIFICATION_SUBMITTED", "Worker verification submitted"),
                    ("WORKER_VERIFICATION_APPROVED", "Worker verification approved"),
                    ("WORKER_VERIFICATION_REJECTED", "Worker verification rejected"),
                    ("SYSTEM", "System notification"),
                ], max_length=48)),
                ("title", models.CharField(max_length=160)),
                ("message", models.CharField(max_length=500)),
                ("is_read", models.BooleanField(default=False)),
                ("read_at", models.DateTimeField(blank=True, null=True)),
                ("requires_action", models.BooleanField(default=False)),
                ("entity_type", models.CharField(choices=[
                    ("TASK", "Task"),
                    ("BID", "Bid"),
                    ("WALLET_TRANSACTION", "Wallet transaction"),
                    ("EXPENSE_CLAIM", "Expense claim"),
                    ("DISPUTE", "Dispute"),
                    ("RATING", "Rating"),
                    ("PROFILE", "Profile"),
                    ("SYSTEM", "System"),
                ], default="SYSTEM", max_length=24)),
                ("entity_id", models.CharField(blank=True, default="", max_length=64)),
                ("metadata", models.JSONField(blank=True, default=dict)),
                ("event_key", models.CharField(blank=True, max_length=180, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("actor_user", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="triggered_notifications", to=settings.AUTH_USER_MODEL)),
                ("recipient_user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="received_notifications", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "db_table": "notifications",
                "ordering": ["-created_at", "-notification_id"],
            },
        ),
        migrations.AddIndex(
            model_name="notification",
            index=models.Index(fields=["recipient_user", "is_read", "-created_at"], name="notif_rec_read_created_idx"),
        ),
        migrations.AddIndex(
            model_name="notification",
            index=models.Index(fields=["recipient_user", "-created_at"], name="notif_rec_created_idx"),
        ),
        migrations.AddIndex(
            model_name="notification",
            index=models.Index(fields=["recipient_user", "requires_action", "-created_at"], name="notif_rec_action_created_idx"),
        ),
        migrations.AddConstraint(
            model_name="notification",
            constraint=models.UniqueConstraint(
                condition=Q(event_key__isnull=False) & ~Q(event_key=""),
                fields=("recipient_user", "event_key"),
                name="uq_notif_recipient_event",
            ),
        ),
        migrations.AddConstraint(
            model_name="notification",
            constraint=models.CheckConstraint(
                condition=Q(is_read=True, read_at__isnull=False) | Q(is_read=False, read_at__isnull=True),
                name="ck_notification_read_timestamp",
            ),
        ),
    ]
