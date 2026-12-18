"""Request and response contracts for the dispute workflow."""
from django.urls import reverse
from rest_framework import serializers
from drf_spectacular.utils import extend_schema_field

from execution.models import TaskDelivery
from execution.serializers import DeliveryReadSerializer
from offers.models import Bid, BidStatus
from payments.expense_models import ExpenseClaim
from payments.expense_serializers import ExpenseClaimReadSerializer
from payments.models import EscrowSettlement, WalletTransaction, WalletTransactionType
from .evidence import MAX_EVIDENCE_FILES, validated_evidence
from accounts.profile_avatar_serializers import (
    get_avatar_id,
    get_avatar_type,
    get_avatar_url,
)
from .models import (
    Dispute,
    DisputeDecision,
    DisputeEvidence,
    DisputeReason,
    DisputeStatusHistory,
    Rating,
    RatingReviewerRole,
)


class StrictInputSerializer(serializers.Serializer):
    def to_internal_value(self, data):
        if not hasattr(data, "keys"):
            raise serializers.ValidationError("Expected an object or multipart form.")
        unexpected = set(data.keys()) - set(self.fields.keys())
        if unexpected:
            raise serializers.ValidationError({
                field: "This field is not accepted." for field in sorted(unexpected)
            })
        return super().to_internal_value(data)


class DisputeCreateSerializer(StrictInputSerializer):
    subject = serializers.CharField(min_length=3, max_length=180, trim_whitespace=True)
    reason_code = serializers.ChoiceField(choices=DisputeReason.choices)
    description = serializers.CharField(min_length=10, max_length=10000, trim_whitespace=True)
    evidence = serializers.ListField(
        child=serializers.FileField(allow_empty_file=False),
        required=False, default=list, max_length=MAX_EVIDENCE_FILES,
    )

    def validate_evidence(self, files):
        return [validated_evidence(file) for file in files]


class DisputeEvidenceUploadSerializer(StrictInputSerializer):
    evidence = serializers.ListField(
        child=serializers.FileField(allow_empty_file=False),
        min_length=1, max_length=MAX_EVIDENCE_FILES,
    )

    def validate_evidence(self, files):
        return [validated_evidence(file) for file in files]


class DisputeDecisionInputSerializer(StrictInputSerializer):
    decision = serializers.ChoiceField(choices=DisputeDecision.choices)
    release_amount = serializers.IntegerField(min_value=1, required=False)
    refund_amount = serializers.IntegerField(min_value=1, required=False)
    decision_reason = serializers.CharField(
        min_length=10, max_length=5000, trim_whitespace=True,
    )

    def validate(self, attrs):
        decision = attrs["decision"]
        has_release = "release_amount" in attrs
        has_refund = "refund_amount" in attrs
        if decision == DisputeDecision.PARTIAL_SETTLEMENT:
            if not (has_release and has_refund):
                raise serializers.ValidationError({
                    "release_amount": "Both release_amount and refund_amount are required for partial settlement."
                })
        elif has_release or has_refund:
            raise serializers.ValidationError(
                "Amounts must not be supplied for full release or full refund."
            )
        return attrs


class DisputeEvidenceReadSerializer(serializers.ModelSerializer):
    uploaded_by_user_id = serializers.UUIDField(read_only=True)
    url = serializers.SerializerMethodField()

    class Meta:
        model = DisputeEvidence
        fields = (
            "evidence_id", "file_name", "mime_type", "size_bytes",
            "uploaded_by_user_id", "created_at", "url",
        )
        read_only_fields = fields

    def get_url(self, evidence):
        url = reverse("dispute-evidence-download", kwargs={
            "task_id": evidence.dispute.task_id,
            "dispute_id": evidence.dispute_id,
            "evidence_id": evidence.pk,
        })
        request = self.context.get("request")
        return request.build_absolute_uri(url) if request else url


class WalletLedgerEntryReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = WalletTransaction
        fields = (
            "transaction_id", "transaction_type", "direction", "amount",
            "currency_code", "description", "idempotency_key", "created_at",
        )
        read_only_fields = fields


class EscrowSettlementReadSerializer(serializers.Serializer):
    settlement_id = serializers.UUIDField()
    strategy = serializers.CharField()
    held_amount = serializers.IntegerField()
    released_amount = serializers.IntegerField()
    refunded_amount = serializers.IntegerField()
    worker_credit_amount = serializers.IntegerField()
    platform_fee_amount = serializers.IntegerField()
    currency_code = serializers.CharField()
    reason = serializers.CharField()
    created_at = serializers.DateTimeField()
    ledger_entries = WalletLedgerEntryReadSerializer(many=True)


class DisputeStatusHistoryReadSerializer(serializers.ModelSerializer):
    changed_by_user_id = serializers.UUIDField(read_only=True, allow_null=True)

    class Meta:
        model = DisputeStatusHistory
        fields = (
            "history_id", "from_status", "to_status", "changed_by_user_id",
            "reason", "metadata", "created_at",
        )
        read_only_fields = fields


class DisputeReadSerializer(serializers.ModelSerializer):
    task_id = serializers.UUIDField(read_only=True)
    escrow_reservation_id = serializers.UUIDField(read_only=True)
    opened_by_user_id = serializers.UUIDField(read_only=True)
    decided_by_user_id = serializers.UUIDField(read_only=True, allow_null=True)
    evidence = DisputeEvidenceReadSerializer(many=True, read_only=True)
    status_history = DisputeStatusHistoryReadSerializer(many=True, read_only=True)
    task_title = serializers.CharField(source="task.title", read_only=True)
    task_status = serializers.CharField(source="task.status", read_only=True)
    employer_name = serializers.CharField(source="task.employer_user.full_name", read_only=True, allow_blank=True)
    escrow_status = serializers.CharField(source="escrow_reservation.status", read_only=True)
    held_amount = serializers.SerializerMethodField()
    executor_profile_id = serializers.SerializerMethodField()
    executor_name = serializers.SerializerMethodField()
    delivery = serializers.SerializerMethodField()
    purchase_receipt_claims = serializers.SerializerMethodField()
    settlement = serializers.SerializerMethodField()

    class Meta:
        model = Dispute
        fields = (
            "dispute_id", "task_id", "task_title", "task_status",
            "employer_name", "executor_profile_id", "executor_name",
            "escrow_reservation_id", "opened_by_user_id", "subject",
            "reason_code", "description", "status", "escrow_status",
            "held_amount", "currency_code", "delivery",
            "purchase_receipt_claims", "evidence", "status_history", "decision",
            "release_amount", "refund_amount", "decision_reason",
            "decided_by_user_id", "decided_at", "closed_at", "settlement",
            "created_at", "updated_at",
        )
        read_only_fields = fields

    @extend_schema_field(serializers.IntegerField())
    def get_held_amount(self, dispute):
        from django.db.models import Sum
        from payments.expense_models import ExpenseClaimStatus

        reimbursed = ExpenseClaim.objects.filter(
            escrow_reservation=dispute.escrow_reservation,
            status=ExpenseClaimStatus.APPROVED,
        ).aggregate(value=Sum("amount_irr"))["value"] or 0
        return max(0, dispute.escrow_reservation.amount - reimbursed)

    @extend_schema_field(serializers.UUIDField(allow_null=True))
    def get_executor_profile_id(self, dispute):
        bid = Bid.objects.filter(
            task_id=dispute.task_id, status=BidStatus.ACCEPTED,
        ).only("executor_profile_id").first()
        return bid.executor_profile_id if bid else None

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_executor_name(self, dispute):
        bid = Bid.objects.select_related("executor_profile__user").filter(
            task_id=dispute.task_id, status=BidStatus.ACCEPTED,
        ).first()
        return bid.executor_profile.user.full_name if bid else None

    @extend_schema_field(DeliveryReadSerializer)
    def get_delivery(self, dispute):
        delivery = TaskDelivery.objects.filter(task_id=dispute.task_id).first()
        if delivery is None:
            return None
        return DeliveryReadSerializer({
            "delivery_id": delivery.pk,
            "task_id": delivery.task_id,
            "summary": delivery.summary,
            "evidence_urls": delivery.evidence_urls,
            "created_at": delivery.created_at,
            "status": dispute.task.status,
        }, context=self.context).data

    @extend_schema_field(ExpenseClaimReadSerializer(many=True))
    def get_purchase_receipt_claims(self, dispute):
        claims = ExpenseClaim.objects.filter(
            task_id=dispute.task_id,
        ).prefetch_related("receipts").order_by("created_at", "claim_id")
        return ExpenseClaimReadSerializer(
            claims, many=True, context=self.context,
        ).data

    @extend_schema_field(EscrowSettlementReadSerializer)
    def get_settlement(self, dispute):
        settlement = EscrowSettlement.objects.filter(
            reservation=dispute.escrow_reservation,
        ).first()
        if settlement is None:
            return None
        ledger_types = [
            WalletTransactionType.ESCROW_RELEASE,
            WalletTransactionType.TASK_EARNINGS,
            WalletTransactionType.PLATFORM_FEE,
            WalletTransactionType.ESCROW_REFUND,
            WalletTransactionType.ARBITRATION_RELEASE,
            WalletTransactionType.ARBITRATION_AWARD,
            WalletTransactionType.ARBITRATION_REFUND,
        ]
        ledger_entries = WalletTransaction.objects.filter(
            task_id=dispute.task_id,
            idempotency_key=settlement.idempotency_key,
            transaction_type__in=ledger_types,
        ).order_by("created_at", "transaction_id")
        return {
            "settlement_id": str(settlement.pk),
            "strategy": settlement.strategy,
            "held_amount": settlement.held_amount,
            "released_amount": settlement.released_amount,
            "refunded_amount": settlement.refunded_amount,
            "worker_credit_amount": settlement.worker_credit_amount,
            "platform_fee_amount": settlement.platform_fee_amount,
            "currency_code": settlement.currency_code,
            "reason": settlement.reason,
            "created_at": settlement.created_at,
            "ledger_entries": WalletLedgerEntryReadSerializer(
                ledger_entries, many=True,
            ).data,
        }


class DisputeListSummarySerializer(serializers.Serializer):
    total = serializers.IntegerField()
    open = serializers.IntegerField()
    under_review = serializers.IntegerField()
    decided = serializers.IntegerField()
    closed = serializers.IntegerField()


class DisputeListResponseSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    summary = DisputeListSummarySerializer()
    results = DisputeReadSerializer(many=True)


class DisputeDecisionResponseSerializer(serializers.Serializer):
    dispute_id = serializers.UUIDField()
    task_id = serializers.UUIDField()
    status = serializers.CharField()
    decision = serializers.CharField()
    escrow_status = serializers.CharField()
    held_amount = serializers.IntegerField()
    release_amount = serializers.IntegerField()
    refund_amount = serializers.IntegerField()
    currency_code = serializers.CharField()
    settlement_id = serializers.UUIDField()
    decision_reason = serializers.CharField()
    decided_at = serializers.DateTimeField()


# ---------------------------------------------------------------------------
# Task ratings and public user reviews
# ---------------------------------------------------------------------------
class RatingInputSerializer(serializers.Serializer):
    score = serializers.IntegerField(min_value=1, max_value=5)
    comment = serializers.CharField(
        required=False,
        allow_blank=True,
        trim_whitespace=True,
        max_length=2000,
        default="",
    )

    def to_internal_value(self, data):
        if not hasattr(data, "keys"):
            raise serializers.ValidationError("Expected a JSON object.")
        extra = set(data.keys()) - {"score", "comment"}
        if extra:
            raise serializers.ValidationError({
                field: "This field is not accepted by this endpoint."
                for field in sorted(extra)
            })
        return super().to_internal_value(data)


class RatingUserSummarySerializer(serializers.Serializer):
    user_id = serializers.UUIDField(source="pk", read_only=True)
    full_name = serializers.CharField(read_only=True, allow_blank=True)
    avatar_type = serializers.SerializerMethodField()
    avatar_id = serializers.SerializerMethodField()
    avatar_url = serializers.SerializerMethodField()

    def get_avatar_type(self, user):
        return get_avatar_type(user)

    def get_avatar_id(self, user):
        return get_avatar_id(user)

    def get_avatar_url(self, user):
        return get_avatar_url(user, self.context.get("request"))


class RatingExistingSerializer(serializers.ModelSerializer):
    class Meta:
        model = Rating
        fields = ["rating_id", "score", "comment", "created_at"]
        read_only_fields = fields


class RatingEligibilityTargetSerializer(RatingUserSummarySerializer):
    pass


class RatingEligibilitySerializer(serializers.Serializer):
    task_id = serializers.UUIDField()
    task_status = serializers.CharField()
    can_rate = serializers.BooleanField()
    reason = serializers.ChoiceField(
        choices=(
            "TASK_NOT_COMPLETED",
            "ALREADY_RATED",
            "NO_ACCEPTED_EXECUTOR",
        ),
        allow_null=True,
    )
    reviewer_role = serializers.ChoiceField(
        choices=RatingReviewerRole.choices,
        allow_null=True,
    )
    target_user = RatingEligibilityTargetSerializer(allow_null=True)
    existing_rating = RatingExistingSerializer(allow_null=True)


class RatingReadSerializer(serializers.ModelSerializer):
    task_id = serializers.UUIDField(read_only=True)
    task_title = serializers.CharField(source="task.title", read_only=True)
    reviewer = RatingUserSummarySerializer(read_only=True)
    reviewee = RatingUserSummarySerializer(read_only=True)

    class Meta:
        model = Rating
        fields = [
            "rating_id",
            "task_id",
            "task_title",
            "reviewer_role",
            "score",
            "comment",
            "reviewer",
            "reviewee",
            "created_at",
        ]
        read_only_fields = fields


class RatingListResponseSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    average_rating = serializers.FloatField()
    rating_count = serializers.IntegerField()
    results = RatingReadSerializer(many=True)
