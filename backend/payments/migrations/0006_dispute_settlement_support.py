"""Add dispute-locked escrow state and immutable settlement audit records."""
import django.db.models.deletion
import tasks.fields
import uuid
from django.conf import settings
from django.db import migrations, models
from django.db.models import F, Q


ESCROW_STATES = [
    ("INITIATED", "Initiated"),
    ("HELD", "Held"),
    ("DISPUTED", "Disputed"),
    ("RELEASED", "Released"),
    ("REFUNDED", "Refunded"),
    ("PARTIALLY_SETTLED", "Partially Settled"),
    ("FAILED", "Failed"),
]

WALLET_TRANSACTION_TYPES = [
    ("DEPOSIT", "Deposit"),
    ("ESCROW_RESERVATION", "Escrow reservation"),
    ("ESCROW_RELEASE", "Escrow release"),
    ("ESCROW_REFUND", "Escrow refund"),
    ("EXPENSE_REIMBURSEMENT", "Expense reimbursement"),
    ("TASK_EARNINGS", "Task earnings"),
    ("PLATFORM_FEE", "Platform fee"),
    ("ARBITRATION_RELEASE", "Arbitration release"),
    ("ARBITRATION_AWARD", "Arbitration award"),
    ("ARBITRATION_REFUND", "Arbitration refund"),
    ("WITHDRAWAL", "Withdrawal"),
    ("WITHDRAWAL_FEE", "Withdrawal fee"),
]


class Migration(migrations.Migration):
    dependencies = [
        ("payments", "0005_split_commission"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="escrowreservation",
            name="ck_escrow_status_valid",
        ),
        migrations.RemoveConstraint(
            model_name="escrowreservation",
            name="uq_escrow_active_task",
        ),
        migrations.AlterField(
            model_name="escrowreservation",
            name="status",
            field=models.CharField(
                max_length=24, default="INITIATED", choices=ESCROW_STATES,
            ),
        ),
        migrations.AddField(
            model_name="escrowreservation",
            name="settled_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddConstraint(
            model_name="escrowreservation",
            constraint=models.CheckConstraint(
                condition=Q(status__in=[value for value, _label in ESCROW_STATES]),
                name="ck_escrow_status_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="escrowreservation",
            constraint=models.UniqueConstraint(
                fields=("task",),
                condition=Q(status__in=[
                    "INITIATED", "HELD", "DISPUTED", "PARTIALLY_SETTLED",
                ]),
                name="uq_escrow_active_task",
            ),
        ),
        migrations.RemoveConstraint(
            model_name="wallettransaction",
            name="ck_wallet_tx_type_valid",
        ),
        migrations.AlterField(
            model_name="wallettransaction",
            name="transaction_type",
            field=models.CharField(max_length=24, choices=WALLET_TRANSACTION_TYPES),
        ),
        migrations.AddConstraint(
            model_name="wallettransaction",
            constraint=models.CheckConstraint(
                condition=Q(transaction_type__in=[
                    value for value, _label in WALLET_TRANSACTION_TYPES
                ]),
                name="ck_wallet_tx_type_valid",
            ),
        ),
        migrations.CreateModel(
            name="EscrowSettlement",
            fields=[
                ("settlement_id", models.UUIDField(
                    primary_key=True, default=uuid.uuid4, editable=False, serialize=False,
                )),
                ("strategy", models.CharField(max_length=24, choices=[
                    ("EMPLOYER_APPROVAL", "Employer approval"),
                    ("FULL_RELEASE", "Full release"),
                    ("FULL_REFUND", "Full refund"),
                    ("PARTIAL_SETTLEMENT", "Partial settlement"),
                ])),
                ("held_amount", models.BigIntegerField()),
                ("released_amount", models.BigIntegerField()),
                ("refunded_amount", models.BigIntegerField()),
                ("worker_credit_amount", models.BigIntegerField(default=0)),
                ("platform_fee_amount", models.BigIntegerField(default=0)),
                ("currency_code", tasks.fields.CurrencyCodeField(default="IRR", max_length=3)),
                ("idempotency_key", models.CharField(max_length=128)),
                ("operation_reference", models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
                ("source_reference", models.UUIDField(blank=True, null=True)),
                ("reason", models.TextField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("created_by_user", models.ForeignKey(
                    blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                    related_name="created_escrow_settlements", to=settings.AUTH_USER_MODEL,
                )),
                ("reservation", models.OneToOneField(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="settlement", to="payments.escrowreservation",
                )),
                ("task", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="escrow_settlements", to="tasks.task",
                )),
            ],
            options={
                "db_table": "escrow_settlements",
                "ordering": ["-created_at", "-settlement_id"],
            },
        ),
        migrations.AddConstraint(
            model_name="escrowsettlement",
            constraint=models.CheckConstraint(
                condition=Q(held_amount__gt=0),
                name="ck_escrow_settle_held_pos",
            ),
        ),
        migrations.AddConstraint(
            model_name="escrowsettlement",
            constraint=models.CheckConstraint(
                condition=Q(released_amount__gte=0)
                & Q(refunded_amount__gte=0)
                & Q(worker_credit_amount__gte=0)
                & Q(platform_fee_amount__gte=0),
                name="ck_escrow_settle_nonneg",
            ),
        ),
        migrations.AddConstraint(
            model_name="escrowsettlement",
            constraint=models.CheckConstraint(
                condition=Q(released_amount=F("held_amount") - F("refunded_amount")),
                name="ck_escrow_settle_sum",
            ),
        ),
        migrations.AddConstraint(
            model_name="escrowsettlement",
            constraint=models.CheckConstraint(
                condition=Q(released_amount=F("worker_credit_amount") + F("platform_fee_amount")),
                name="ck_escrow_settle_breakdown",
            ),
        ),
        migrations.AddConstraint(
            model_name="escrowsettlement",
            constraint=models.CheckConstraint(
                condition=Q(strategy__in=[
                    "EMPLOYER_APPROVAL", "FULL_RELEASE", "FULL_REFUND",
                    "PARTIAL_SETTLEMENT",
                ]),
                name="ck_escrow_settle_strategy",
            ),
        ),
    ]
