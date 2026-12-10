from rest_framework import serializers

from .models import (
    Wallet,
    WalletDeposit,
    WalletTransaction,
    WalletTransactionType,
)


class WalletSummarySerializer(serializers.ModelSerializer):
    total_balance = serializers.IntegerField(read_only=True)
    reserved_labor_amount = serializers.IntegerField(read_only=True, help_text="Agreed gross labor still held for active reservations, in IRR.")
    reserved_disputed_amount = serializers.IntegerField(read_only=True, help_text="Remaining escrow amount locked by open disputes, in IRR.")
    reserved_expense_amount = serializers.IntegerField(read_only=True, help_text="Remaining purchase budget, excluding already approved and reimbursed claims, in IRR.")
    reserved_employer_fee_amount = serializers.IntegerField(read_only=True, help_text="Employer commission held for active reservations; not yet recognized as revenue, in IRR.")
    reserved_task_budget = serializers.IntegerField(read_only=True, help_text="Remaining gross labor plus remaining purchase budget; excludes employer commission, in IRR. Not spendable balance.")
    reserved_unclassified_amount = serializers.IntegerField(read_only=True, help_text="Reserved balance minus classified held components; nonzero indicates other/legacy holds or a reconciliation discrepancy, in IRR.")
    balance_excluding_reserved_employer_fee = serializers.IntegerField(read_only=True, help_text="Available plus reserved balance minus classified employer commission, in IRR. Display only; use available_balance for spendable funds.")

    class Meta:
        model = Wallet
        fields = (
            "wallet_id",
            "currency_code",
            "total_balance",
            "available_balance",
            "reserved_balance",
            "reserved_labor_amount",
            "reserved_disputed_amount",
            "reserved_expense_amount",
            "reserved_employer_fee_amount",
            "reserved_task_budget",
            "reserved_unclassified_amount",
            "balance_excluding_reserved_employer_fee",
            "updated_at",
        )
        read_only_fields = fields


class WalletTransactionSerializer(serializers.ModelSerializer):
    type = serializers.CharField(source="transaction_type", read_only=True)
    status = serializers.CharField(read_only=True)
    task_id = serializers.UUIDField(read_only=True, allow_null=True)
    title = serializers.SerializerMethodField()

    class Meta:
        model = WalletTransaction
        fields = (
            "transaction_id",
            "type",
            "direction",
            "amount",
            "currency_code",
            "status",
            "title",
            "description",
            "task_id",
            "created_at",
        )
        read_only_fields = fields

    def get_title(self, obj):
        titles = {
            WalletTransactionType.DEPOSIT: "Wallet deposit",
            WalletTransactionType.ESCROW_RESERVATION: "Escrow reservation",
            WalletTransactionType.ESCROW_RELEASE: "Escrow release",
            WalletTransactionType.ESCROW_REFUND: "Escrow refund",
            WalletTransactionType.TASK_EARNINGS: "Task earnings",
            WalletTransactionType.EXPENSE_REIMBURSEMENT: "Expense reimbursement",
            WalletTransactionType.PLATFORM_FEE: "Platform service fee",
            WalletTransactionType.ARBITRATION_RELEASE: "Arbitration escrow release",
            WalletTransactionType.ARBITRATION_AWARD: "Arbitration award",
            WalletTransactionType.ARBITRATION_REFUND: "Arbitration refund",
            WalletTransactionType.WITHDRAWAL: "Wallet withdrawal",
            WalletTransactionType.WITHDRAWAL_FEE: "Withdrawal fee",
        }
        return titles.get(obj.transaction_type, "Wallet transaction")


class WalletDepositRequestSerializer(serializers.Serializer):
    amount = serializers.IntegerField(min_value=1, max_value=(2**63) - 1)


class WalletDepositResponseSerializer(serializers.ModelSerializer):
    class Meta:
        model = WalletDeposit
        fields = (
            "deposit_id",
            "status",
            "amount",
            "currency_code",
            "payment_url",
            "expires_at",
        )
        read_only_fields = fields
