from django.db import migrations, models
from django.db.models import F, Q


TYPES = [("DEPOSIT", "Deposit"), ("ESCROW_RESERVATION", "Escrow reservation"),
         ("ESCROW_RELEASE", "Escrow release"), ("ESCROW_REFUND", "Escrow refund"),
         ("EXPENSE_REIMBURSEMENT", "Expense reimbursement"), ("TASK_EARNINGS", "Task earnings"),
         ("PLATFORM_FEE", "Platform fee"), ("WITHDRAWAL", "Withdrawal"),
         ("WITHDRAWAL_FEE", "Withdrawal fee")]


class Migration(migrations.Migration):
    dependencies = [("payments", "0004_expense_claims")]
    operations = [
        migrations.AddField(model_name="escrowreservation", name="employer_fee_rate_bps",
                            field=models.PositiveSmallIntegerField(default=0)),
        migrations.AddField(model_name="escrowreservation", name="employer_fee_amount",
                            field=models.BigIntegerField(default=0)),
        migrations.RemoveConstraint(model_name="escrowreservation", name="ck_escrow_amount_components"),
        migrations.AddConstraint(model_name="escrowreservation", constraint=models.CheckConstraint(
            condition=Q(amount=F("labor_amount") + F("expense_amount") + F("employer_fee_amount")),
            name="ck_escrow_amount_components")),
        migrations.AddConstraint(model_name="escrowreservation", constraint=models.CheckConstraint(
            condition=Q(employer_fee_rate_bps__lte=10_000, employer_fee_amount__gte=0) & Q(employer_fee_amount__lte=F("labor_amount")),
            name="ck_escrow_employer_fee_valid")),
        migrations.AddConstraint(model_name="escrowreservation", constraint=models.CheckConstraint(
            condition=Q(fee_payer="SPLIT") | Q(employer_fee_rate_bps=0, employer_fee_amount=0),
            name="ck_escrow_employer_fee_payer")),
        migrations.RemoveConstraint(model_name="wallettransaction", name="ck_wallet_tx_type_valid"),
        migrations.AlterField(model_name="wallettransaction", name="transaction_type",
                              field=models.CharField(max_length=24, choices=TYPES)),
        migrations.AddConstraint(model_name="wallettransaction", constraint=models.CheckConstraint(
            condition=Q(transaction_type__in=[value for value, label in TYPES]), name="ck_wallet_tx_type_valid")),
    ]
