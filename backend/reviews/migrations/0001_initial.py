"""Create dispute cases, evidence and append-only dispute history."""
import django.db.models.deletion
import tasks.fields
import uuid
from django.conf import settings
from django.db import migrations, models
from django.db.models import Q


DISPUTE_STATUSES = [
    ("OPEN", "Open"),
    ("UNDER_REVIEW", "Under Review"),
    ("DECIDED", "Decided"),
    ("CLOSED", "Closed"),
]

DISPUTE_DECISIONS = [
    ("FULL_RELEASE", "Full release to executor"),
    ("FULL_REFUND", "Full refund to employer"),
    ("PARTIAL_SETTLEMENT", "Partial settlement"),
]

DISPUTE_REASONS = [
    ("QUALITY", "Quality not as agreed"),
    ("INCOMPLETE", "Incomplete delivery"),
    ("LATE_DELIVERY", "Late delivery"),
    ("NOT_AS_DESCRIBED", "Not as described"),
    ("COMMUNICATION", "Communication issue"),
    ("OTHER", "Other"),
]


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("accounts", "0014_workerverificationidentity"),
        ("tasks", "0008_saved_task"),
        ("payments", "0006_dispute_settlement_support"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Dispute",
            fields=[
                ("dispute_id", models.UUIDField(
                    primary_key=True, default=uuid.uuid4, editable=False, serialize=False,
                )),
                ("subject", models.CharField(max_length=180)),
                ("reason_code", models.CharField(max_length=32, choices=DISPUTE_REASONS)),
                ("description", models.TextField()),
                ("status", models.CharField(max_length=16, default="OPEN", choices=DISPUTE_STATUSES)),
                ("decision", models.CharField(max_length=24, blank=True, null=True, choices=DISPUTE_DECISIONS)),
                ("release_amount", models.BigIntegerField(default=0)),
                ("refund_amount", models.BigIntegerField(default=0)),
                ("currency_code", tasks.fields.CurrencyCodeField(default="IRR", max_length=3)),
                ("decision_reason", models.TextField(blank=True, default="")),
                ("decided_at", models.DateTimeField(blank=True, null=True)),
                ("closed_at", models.DateTimeField(blank=True, null=True)),
                ("lock_operation_reference", models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
                ("decision_operation_reference", models.UUIDField(blank=True, null=True, unique=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("decided_by_user", models.ForeignKey(
                    blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                    related_name="decided_disputes", to=settings.AUTH_USER_MODEL,
                )),
                ("escrow_reservation", models.OneToOneField(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="dispute", to="payments.escrowreservation",
                )),
                ("opened_by_user", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="opened_disputes", to=settings.AUTH_USER_MODEL,
                )),
                ("task", models.OneToOneField(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="dispute", to="tasks.task",
                )),
            ],
            options={
                "db_table": "disputes",
                "ordering": ["-created_at", "-dispute_id"],
            },
        ),
        migrations.AddConstraint(
            model_name="dispute",
            constraint=models.CheckConstraint(
                condition=Q(status__in=[value for value, _label in DISPUTE_STATUSES]),
                name="ck_dispute_status_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="dispute",
            constraint=models.CheckConstraint(
                condition=Q(decision__isnull=True)
                | Q(decision__in=[value for value, _label in DISPUTE_DECISIONS]),
                name="ck_dispute_decision_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="dispute",
            constraint=models.CheckConstraint(
                condition=Q(release_amount__gte=0) & Q(refund_amount__gte=0),
                name="ck_dispute_amounts_nonneg",
            ),
        ),
        migrations.AddConstraint(
            model_name="dispute",
            constraint=models.CheckConstraint(
                condition=Q(status__in=["OPEN", "UNDER_REVIEW"])
                | Q(
                    decision__isnull=False,
                    decided_by_user__isnull=False,
                    decided_at__isnull=False,
                    decision_operation_reference__isnull=False,
                ) & ~Q(decision_reason=""),
                name="ck_dispute_decision_audit",
            ),
        ),
        migrations.AddConstraint(
            model_name="dispute",
            constraint=models.CheckConstraint(
                condition=Q(status="CLOSED", closed_at__isnull=False)
                | (~Q(status="CLOSED") & Q(closed_at__isnull=True)),
                name="ck_dispute_closed_timestamp",
            ),
        ),
        migrations.CreateModel(
            name="DisputeStatusHistory",
            fields=[
                ("history_id", models.UUIDField(
                    primary_key=True, default=uuid.uuid4, editable=False, serialize=False,
                )),
                ("from_status", models.CharField(max_length=16, blank=True, null=True, choices=DISPUTE_STATUSES)),
                ("to_status", models.CharField(max_length=16, choices=DISPUTE_STATUSES)),
                ("reason", models.TextField()),
                ("metadata", models.JSONField(blank=True, default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("changed_by_user", models.ForeignKey(
                    blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                    related_name="dispute_status_changes", to=settings.AUTH_USER_MODEL,
                )),
                ("dispute", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="status_history", to="reviews.dispute",
                )),
            ],
            options={
                "db_table": "dispute_status_history",
                "ordering": ["created_at", "history_id"],
            },
        ),
        migrations.AddConstraint(
            model_name="disputestatushistory",
            constraint=models.CheckConstraint(
                condition=Q(to_status__in=[value for value, _label in DISPUTE_STATUSES]),
                name="ck_dispute_history_to_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="disputestatushistory",
            constraint=models.CheckConstraint(
                condition=Q(from_status__isnull=True)
                | Q(from_status__in=[value for value, _label in DISPUTE_STATUSES]),
                name="ck_dispute_history_from_valid",
            ),
        ),
        migrations.CreateModel(
            name="DisputeEvidence",
            fields=[
                ("evidence_id", models.UUIDField(
                    primary_key=True, default=uuid.uuid4, editable=False, serialize=False,
                )),
                ("storage_key", models.CharField(max_length=512, unique=True)),
                ("file_name", models.CharField(max_length=255)),
                ("mime_type", models.CharField(max_length=32)),
                ("size_bytes", models.PositiveIntegerField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("dispute", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="evidence", to="reviews.dispute",
                )),
                ("uploaded_by_user", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="uploaded_dispute_evidence", to=settings.AUTH_USER_MODEL,
                )),
            ],
            options={
                "db_table": "dispute_evidence",
                "ordering": ["created_at", "evidence_id"],
            },
        ),
        migrations.AddConstraint(
            model_name="disputeevidence",
            constraint=models.CheckConstraint(
                condition=Q(size_bytes__gt=0),
                name="ck_dispute_evidence_size",
            ),
        ),
    ]
