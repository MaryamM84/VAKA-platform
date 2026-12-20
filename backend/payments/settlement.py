"""Idempotent employer settlement and Strategy-based referee settlement."""
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied

from accounts.models import UserRole
from execution.models import TaskDelivery
from offers.models import Bid, BidStatus
from tasks.choices import TaskStatus
from tasks.lifecycle import transition_task_locked
from tasks.models import Task

from .expense_models import ExpenseClaim, ExpenseClaimStatus
from .hold_gateway import (
    read_verified_disputed_reservation,
    read_verified_held_reservation,
)
from .idempotency import (
    begin_idempotent_operation,
    complete_idempotent_operation,
    ledger_idempotency_key,
)
from .lifecycle import EscrowSnapshot, EscrowStatus, VerifiedFinancialEvent
from .models import (
    EscrowReservation, EscrowSettlement, Wallet, WalletTransaction,
    WalletTransactionDirection as Direction,
    WalletTransactionType as Kind,
)
from .services import WalletOperationConflict, get_or_create_wallet
from .strategies import SettlementStrategyError, get_settlement_strategy


MAX_WALLET_BALANCE = 2**63 - 1


def _summary(reservation, reimbursed):
    net_labor = reservation.labor_amount - reservation.platform_fee_amount
    total_fee = reservation.employer_fee_amount + reservation.platform_fee_amount
    unused_expenses = reservation.expense_amount - reimbursed
    return {
        "task_id": str(reservation.task_id),
        "reservation_id": str(reservation.pk),
        "task_status": TaskStatus.COMPLETED,
        "escrow_status": EscrowStatus.RELEASED.value,
        "currency_code": reservation.currency_code,
        "reserved_amount": reservation.amount,
        "worker_labor_paid": net_labor,
        "expenses_reimbursed": reimbursed,
        "unused_expenses_refunded": unused_expenses,
        "employer_fee_amount": reservation.employer_fee_amount,
        "worker_fee_amount": reservation.platform_fee_amount,
        "total_platform_fee_amount": total_fee,
        "worker_total_received": net_labor + reimbursed,
        "employer_total_paid": reservation.amount - unused_expenses,
    }


def _post(
    *, reservation, wallet, kind, amount, available_delta, reserved_delta,
    direction, key, description, linked=True,
):
    if not amount:
        return None
    entry = WalletTransaction(
        wallet=wallet,
        task_id=reservation.task_id,
        escrow_reservation=reservation if linked else None,
        transaction_type=kind,
        direction=direction,
        amount=amount,
        available_balance_delta=available_delta,
        reserved_balance_delta=reserved_delta,
        currency_code=reservation.currency_code,
        idempotency_key=key,
        description=description,
    )
    entry.full_clean()
    entry.save(force_insert=True)
    from notifications.services import notify_wallet_transaction
    notify_wallet_transaction(entry)
    return entry


def _approved_expense_total(*, reservation):
    return ExpenseClaim.objects.filter(
        escrow_reservation=reservation,
        status=ExpenseClaimStatus.APPROVED,
    ).aggregate(value=Sum("amount_irr"))["value"] or 0


def _locked_wallets(*, reservation, worker_user):
    worker_wallet = get_or_create_wallet(user=worker_user)
    wallets = {
        wallet.pk: wallet
        for wallet in Wallet.objects.select_for_update()
        .filter(pk__in=[reservation.wallet_id, worker_wallet.pk])
        .order_by("wallet_id")
    }
    return wallets[reservation.wallet_id], wallets[worker_wallet.pk]


@transaction.atomic
def approve_and_settle_task(*, task_id, actor, idempotency_key):
    """Employer approval and standard settlement in one atomic operation.

    The operation is keyed by Idempotency-Key. Purchase reimbursements already
    paid through ExpenseClaim are excluded from the remaining hold. The normal
    approval policy keeps worker labor, platform fees and unused purchase funds
    as separate ledger components.
    """
    task = Task.objects.select_for_update().filter(
        pk=task_id, deleted_at__isnull=True,
    ).first()
    if task is None or task.employer_user_id != actor.pk:
        raise NotFound("Task not found.")
    if not actor.is_active or not UserRole.objects.filter(
        user=actor, role__code="EMPLOYER",
    ).exists():
        raise PermissionDenied("Only the active task employer may approve delivery.")

    idem_record, replay = begin_idempotent_operation(
        user=actor,
        operation_type="TASK_DELIVERY_SETTLEMENT",
        idempotency_key=idempotency_key,
        payload={"task_id": str(task.pk), "operation": "EMPLOYER_APPROVAL"},
    )
    if replay:
        settlement = EscrowSettlement.objects.filter(
            task=task, strategy=EscrowSettlement.Strategy.EMPLOYER_APPROVAL,
            idempotency_key=idem_record.response_body.get("ledger_key", ""),
        ).first()
        if settlement is None:
            raise WalletOperationConflict(
                "The idempotent approval has no matching settlement record."
            )
        return idem_record.response_body["result"]

    bid = Bid.objects.select_for_update().select_related(
        "executor_profile", "executor_profile__user",
    ).filter(task=task, status=BidStatus.ACCEPTED).first()
    if bid is None or bid.executor_profile.user_id == actor.pk:
        raise WalletOperationConflict("A valid assigned worker is required.")
    if task.status not in (TaskStatus.SUBMITTED, TaskStatus.APPROVED):
        raise WalletOperationConflict("Only submitted delivery can be settled.")

    reservation = EscrowReservation.objects.select_for_update().filter(
        task=task, bid=bid, status=EscrowStatus.HELD.value,
    ).first()
    if reservation is None:
        raise WalletOperationConflict("Matching HELD escrow reservation not found.")
    if not TaskDelivery.objects.filter(
        task=task, executor_profile_id=bid.executor_profile_id,
    ).exists():
        raise WalletOperationConflict("Recorded delivery evidence is required.")
    if read_verified_held_reservation(task_id=task.pk, bid_id=bid.pk) is None:
        raise WalletOperationConflict("A verified escrow hold is required.")

    claims = ExpenseClaim.objects.filter(escrow_reservation=reservation)
    if claims.filter(status=ExpenseClaimStatus.PENDING).exists():
        raise WalletOperationConflict(
            "Approve or reject pending expense claims before settlement."
        )
    reimbursed = _approved_expense_total(reservation=reservation)
    if not 0 <= reimbursed <= reservation.expense_amount:
        raise WalletOperationConflict("Invalid expense reimbursement total.")

    result = _summary(reservation, reimbursed)
    held_amount = reservation.amount - reimbursed
    worker_credit = result["worker_labor_paid"]
    platform_fee = result["total_platform_fee_amount"]
    employer_refund = result["unused_expenses_refunded"]
    released_amount = worker_credit + platform_fee

    if released_amount + employer_refund != held_amount:
        raise WalletOperationConflict("Settlement components do not reconcile to held escrow.")
    if min(worker_credit, platform_fee, employer_refund) < 0:
        raise WalletOperationConflict("Settlement components cannot be negative.")

    employer_wallet, worker_wallet = _locked_wallets(
        reservation=reservation, worker_user=bid.executor_profile.user,
    )
    if (
        employer_wallet.reserved_balance < held_amount
        or employer_wallet.currency_code != reservation.currency_code
        or worker_wallet.currency_code != reservation.currency_code
        or worker_wallet.available_balance > MAX_WALLET_BALANCE - worker_credit
        or employer_wallet.available_balance > MAX_WALLET_BALANCE - employer_refund
    ):
        raise WalletOperationConflict("Insufficient held funds or invalid wallet balance/currency.")

    ledger_key = ledger_idempotency_key(
        operation_type="TASK_DELIVERY_SETTLEMENT",
        user_id=actor.pk, resource_id=task.pk, request_key=idempotency_key,
    )

    if task.status == TaskStatus.SUBMITTED:
        transition_task_locked(
            task=task, target=TaskStatus.APPROVED, event="delivery_approved",
            actor=actor, reason="Employer approved submitted delivery",
        )

    _post(
        reservation=reservation, wallet=employer_wallet, kind=Kind.ESCROW_RELEASE,
        amount=worker_credit, available_delta=0, reserved_delta=-worker_credit,
        direction=Direction.DEBIT, key=ledger_key,
        description="Net task labor released to the assigned executor",
    )
    _post(
        reservation=reservation, wallet=worker_wallet, kind=Kind.TASK_EARNINGS,
        amount=worker_credit, available_delta=worker_credit, reserved_delta=0,
        direction=Direction.CREDIT, key=ledger_key,
        description="Net task labor earnings", linked=False,
    )
    _post(
        reservation=reservation, wallet=employer_wallet, kind=Kind.PLATFORM_FEE,
        amount=platform_fee, available_delta=0, reserved_delta=-platform_fee,
        direction=Direction.DEBIT, key=ledger_key,
        description=(
            f"Platform commission: employer={reservation.employer_fee_amount}, "
            f"worker={reservation.platform_fee_amount} {reservation.currency_code}"
        ),
    )
    _post(
        reservation=reservation, wallet=employer_wallet, kind=Kind.ESCROW_REFUND,
        amount=employer_refund, available_delta=employer_refund,
        reserved_delta=-employer_refund, direction=Direction.CREDIT,
        key=ledger_key, description="Unused purchase budget returned to employer",
    )

    employer_wallet.reserved_balance -= held_amount
    employer_wallet.available_balance += employer_refund
    worker_wallet.available_balance += worker_credit
    employer_wallet.save(update_fields=["reserved_balance", "available_balance", "updated_at"])
    worker_wallet.save(update_fields=["available_balance", "updated_at"])

    EscrowSnapshot(EscrowStatus.HELD).transition(EscrowStatus.RELEASED)
    now = timezone.now()
    reservation.status = EscrowStatus.RELEASED.value
    reservation.released_at = now
    reservation.settled_at = now
    reservation.save(update_fields=["status", "released_at", "settled_at"])

    settlement = EscrowSettlement(
        reservation=reservation,
        task=task,
        strategy=EscrowSettlement.Strategy.EMPLOYER_APPROVAL,
        held_amount=held_amount,
        released_amount=released_amount,
        refunded_amount=employer_refund,
        worker_credit_amount=worker_credit,
        platform_fee_amount=platform_fee,
        currency_code=reservation.currency_code,
        idempotency_key=ledger_key,
        source_reference=task.pk,
        created_by_user=actor,
        reason="Employer approved submitted delivery.",
    )
    settlement.full_clean()
    settlement.save(force_insert=True)

    transition_task_locked(
        task=task, target=TaskStatus.COMPLETED, event="settlement_confirmed",
        actor=None, reason="Atomic wallet settlement completed",
        metadata={"settlement_reference": str(settlement.pk)},
        financial_event=VerifiedFinancialEvent(
            state=EscrowStatus.RELEASED,
            escrow_reference=str(reservation.pk),
            operation_reference=str(settlement.operation_reference),
            idempotency_key=ledger_key,
            task_reference=str(task.pk),
            bid_reference=str(bid.pk),
        ),
    )
    from notifications.services import notify_task_completed
    notify_task_completed(task, bid, actor=actor)

    complete_idempotent_operation(
        record=idem_record,
        response_body={"ledger_key": ledger_key, "result": result},
        response_status=200,
    )
    return result


@transaction.atomic
def resolve_dispute(
    *, dispute_id, actor, idempotency_key, decision, decision_reason,
    release_amount=None, refund_amount=None,
):
    """Apply a referee strategy to the dispute-locked remaining escrow."""
    from reviews.dispute_lifecycle import DisputeSnapshot, DisputeStatus
    from reviews.models import Dispute, DisputeDecision, DisputeStatusHistory

    if not actor or not actor.is_active or not UserRole.objects.filter(
        user=actor, role__code="ARBITER",
    ).exists():
        raise PermissionDenied("Only an active ARBITER may record a dispute ruling.")

    task_id = Dispute.objects.filter(pk=dispute_id).values_list("task_id", flat=True).first()
    if task_id is None:
        raise NotFound("Dispute not found.")
    task = Task.objects.select_for_update().filter(pk=task_id, deleted_at__isnull=True).first()
    if task is None:
        raise NotFound("Task not found.")
    dispute = Dispute.objects.select_for_update().select_related(
        "escrow_reservation",
    ).filter(pk=dispute_id, task=task).first()
    if dispute is None:
        raise NotFound("Dispute not found.")

    idem_record, replay = begin_idempotent_operation(
        user=actor,
        operation_type="DISPUTE_SETTLEMENT",
        idempotency_key=idempotency_key,
        payload={
            "dispute_id": str(dispute.pk),
            "decision": decision,
            "release_amount": release_amount,
            "refund_amount": refund_amount,
            "decision_reason": decision_reason,
        },
    )
    if replay:
        settlement = EscrowSettlement.objects.filter(
            reservation=dispute.escrow_reservation,
            idempotency_key=idem_record.response_body.get("ledger_key", ""),
        ).first()
        if settlement is None:
            raise WalletOperationConflict(
                "The idempotent ruling has no matching settlement record."
            )
        return idem_record.response_body["result"]

    if dispute.status != DisputeStatus.UNDER_REVIEW.value:
        raise WalletOperationConflict("Only an UNDER_REVIEW dispute can be decided.")
    if task.status != TaskStatus.DISPUTED:
        raise WalletOperationConflict("The task must remain in DISPUTED state.")

    bid = Bid.objects.select_for_update().select_related(
        "executor_profile", "executor_profile__user",
    ).filter(task=task, status=BidStatus.ACCEPTED).first()
    if bid is None:
        raise WalletOperationConflict("The accepted executor is no longer available.")

    reservation = EscrowReservation.objects.select_for_update().filter(
        pk=dispute.escrow_reservation_id,
        task=task, bid=bid, status=EscrowStatus.DISPUTED.value,
    ).first()
    if reservation is None:
        raise WalletOperationConflict("The escrow is not locked for this dispute.")
    if read_verified_disputed_reservation(task_id=task.pk, bid_id=bid.pk) is None:
        raise WalletOperationConflict("The dispute-locked escrow could not be verified.")

    reimbursed = _approved_expense_total(reservation=reservation)
    if reimbursed < 0 or reimbursed > reservation.expense_amount:
        raise WalletOperationConflict("Approved purchase reimbursements do not reconcile.")
    held_amount = reservation.amount - reimbursed
    if held_amount <= 0:
        raise WalletOperationConflict("No remaining escrow funds are available for a ruling.")

    try:
        strategy = get_settlement_strategy(decision)
        allocation = strategy.calculate(
            held_amount=held_amount,
            release_amount=release_amount,
            refund_amount=refund_amount,
        )
    except SettlementStrategyError as exc:
        raise WalletOperationConflict(str(exc)) from exc

    employer_wallet, worker_wallet = _locked_wallets(
        reservation=reservation, worker_user=bid.executor_profile.user,
    )
    if (
        employer_wallet.reserved_balance < held_amount
        or employer_wallet.currency_code != reservation.currency_code
        or worker_wallet.currency_code != reservation.currency_code
        or worker_wallet.available_balance > MAX_WALLET_BALANCE - allocation.released_amount
        or employer_wallet.available_balance > MAX_WALLET_BALANCE - allocation.refunded_amount
    ):
        raise WalletOperationConflict("Insufficient held funds or invalid wallet balance/currency.")

    ledger_key = ledger_idempotency_key(
        operation_type="DISPUTE_SETTLEMENT",
        user_id=actor.pk, resource_id=dispute.pk, request_key=idempotency_key,
    )

    _post(
        reservation=reservation, wallet=employer_wallet,
        kind=Kind.ARBITRATION_RELEASE, amount=allocation.released_amount,
        available_delta=0, reserved_delta=-allocation.released_amount,
        direction=Direction.DEBIT, key=ledger_key,
        description=f"Arbitration release for dispute {dispute.pk}",
    )
    _post(
        reservation=reservation, wallet=worker_wallet,
        kind=Kind.ARBITRATION_AWARD, amount=allocation.released_amount,
        available_delta=allocation.released_amount, reserved_delta=0,
        direction=Direction.CREDIT, key=ledger_key,
        description=f"Arbitration award for dispute {dispute.pk}",
        linked=False,
    )
    _post(
        reservation=reservation, wallet=employer_wallet,
        kind=Kind.ARBITRATION_REFUND, amount=allocation.refunded_amount,
        available_delta=allocation.refunded_amount,
        reserved_delta=-allocation.refunded_amount,
        direction=Direction.CREDIT, key=ledger_key,
        description=f"Arbitration refund for dispute {dispute.pk}",
    )

    employer_wallet.reserved_balance -= held_amount
    employer_wallet.available_balance += allocation.refunded_amount
    worker_wallet.available_balance += allocation.released_amount
    employer_wallet.save(update_fields=["reserved_balance", "available_balance", "updated_at"])
    worker_wallet.save(update_fields=["available_balance", "updated_at"])

    if decision == DisputeDecision.FULL_RELEASE:
        escrow_target = EscrowStatus.RELEASED
        task_target = TaskStatus.COMPLETED
        task_event = "arbitration_settled"
    elif decision == DisputeDecision.FULL_REFUND:
        escrow_target = EscrowStatus.REFUNDED
        task_target = TaskStatus.CANCELLED
        task_event = "arbitration_refunded"
    else:
        escrow_target = EscrowStatus.PARTIALLY_SETTLED
        task_target = TaskStatus.COMPLETED
        task_event = "arbitration_settled"

    EscrowSnapshot(EscrowStatus.DISPUTED).transition(escrow_target)
    now = timezone.now()
    reservation.status = escrow_target.value
    reservation.settled_at = now
    if allocation.released_amount:
        reservation.released_at = now
    reservation.save(update_fields=["status", "settled_at", "released_at"])

    settlement = EscrowSettlement(
        reservation=reservation,
        task=task,
        strategy=decision,
        held_amount=allocation.held_amount,
        released_amount=allocation.released_amount,
        refunded_amount=allocation.refunded_amount,
        worker_credit_amount=allocation.released_amount,
        platform_fee_amount=0,
        currency_code=reservation.currency_code,
        idempotency_key=ledger_key,
        source_reference=dispute.pk,
        created_by_user=actor,
        reason=decision_reason,
    )
    settlement.full_clean()
    settlement.save(force_insert=True)

    old_dispute_status = dispute.status
    dispute.status = DisputeStatus.DECIDED.value
    dispute.decision = decision
    dispute.release_amount = allocation.released_amount
    dispute.refund_amount = allocation.refunded_amount
    dispute.decision_reason = decision_reason
    dispute.decided_by_user = actor
    dispute.decided_at = now
    dispute.decision_operation_reference = settlement.operation_reference
    dispute.full_clean()
    dispute.save(update_fields=[
        "status", "decision", "release_amount", "refund_amount",
        "decision_reason", "decided_by_user", "decided_at",
        "decision_operation_reference", "updated_at",
    ])
    DisputeSnapshot(DisputeStatus(old_dispute_status)).transition(
        DisputeStatus.DECIDED,
    )
    DisputeStatusHistory.objects.create(
        dispute=dispute,
        from_status=old_dispute_status,
        to_status=DisputeStatus.DECIDED.value,
        changed_by_user=actor,
        reason=decision_reason,
        metadata={
            "settlement_id": str(settlement.pk),
            "held_amount": allocation.held_amount,
            "released_amount": allocation.released_amount,
            "refunded_amount": allocation.refunded_amount,
        },
    )

    was_cancellation_review = task.status == TaskStatus.CANCELLATION_REVIEW
    transition_task_locked(
        task=task,
        target=task_target,
        event=task_event,
        actor=None,
        reason=f"Arbiter recorded {decision} ruling.",
        metadata={
            "decision_reference": str(dispute.pk),
            "settlement_reference": str(settlement.pk),
        },
        financial_event=VerifiedFinancialEvent(
            state=escrow_target,
            escrow_reference=str(reservation.pk),
            operation_reference=str(settlement.operation_reference),
            idempotency_key=ledger_key,
            task_reference=str(task.pk),
            bid_reference=str(bid.pk),
        ),
    )
    from notifications.services import (
        notify_dispute_decided,
        notify_task_cancellation_resolved,
        notify_task_completed,
    )
    notify_dispute_decided(dispute, bid=bid, actor=actor)
    if was_cancellation_review:
        notify_task_cancellation_resolved(
            task, bid, actor=actor,
            cancelled=(task_target == TaskStatus.CANCELLED),
        )
    if task_target == TaskStatus.COMPLETED:
        notify_task_completed(task, bid, actor=actor)
    elif task_target == TaskStatus.CANCELLED and not was_cancellation_review:
        notify_task_cancellation_resolved(
            task, bid, actor=actor, cancelled=True,
        )

    result = {
        "dispute_id": str(dispute.pk),
        "task_id": str(task.pk),
        "status": DisputeStatus.DECIDED.value,
        "decision": decision,
        "escrow_status": escrow_target.value,
        "held_amount": allocation.held_amount,
        "release_amount": allocation.released_amount,
        "refund_amount": allocation.refunded_amount,
        "currency_code": reservation.currency_code,
        "settlement_id": str(settlement.pk),
        "decision_reason": decision_reason,
        "decided_at": now.isoformat(),
    }
    complete_idempotent_operation(
        record=idem_record,
        response_body={"ledger_key": ledger_key, "result": result},
        response_status=200,
    )
    return result
