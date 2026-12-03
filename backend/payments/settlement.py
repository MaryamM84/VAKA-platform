"""Employer approval and atomic internal-wallet settlement of submitted work."""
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
from .hold_gateway import read_verified_held_reservation
from .lifecycle import EscrowSnapshot, EscrowStatus, VerifiedFinancialEvent
from .models import EscrowReservation, Wallet, WalletTransaction, WalletTransactionDirection as Direction, WalletTransactionType as Kind
from .services import WalletOperationConflict, get_or_create_wallet


def _summary(reservation, reimbursed):
    return {
        "task_id": reservation.task_id,
        "reservation_id": reservation.pk,
        "task_status": TaskStatus.COMPLETED,
        "escrow_status": EscrowStatus.RELEASED.value,
        "currency_code": reservation.currency_code,
        "reserved_amount": reservation.amount,
        "worker_labor_paid": reservation.labor_amount - reservation.platform_fee_amount,
        "expenses_reimbursed": reimbursed,
        "unused_expenses_refunded": reservation.expense_amount - reimbursed,
        "employer_fee_amount": reservation.employer_fee_amount,
        "worker_fee_amount": reservation.platform_fee_amount,
        "total_platform_fee_amount": reservation.employer_fee_amount + reservation.platform_fee_amount,
        "worker_total_received": reservation.labor_amount - reservation.platform_fee_amount + reimbursed,
        "employer_total_paid": reservation.amount - (reservation.expense_amount - reimbursed),
    }


def _post(*, reservation, wallet, kind, amount, available_delta, reserved_delta, direction, key, description, linked=True):
    if not amount:
        return None
    entry = WalletTransaction(
        wallet=wallet, task_id=reservation.task_id,
        escrow_reservation=reservation if linked else None,
        transaction_type=kind, direction=direction, amount=amount,
        available_balance_delta=available_delta, reserved_balance_delta=reserved_delta,
        currency_code=reservation.currency_code, idempotency_key=key, description=description,
    )
    entry.full_clean()
    entry.save(force_insert=True)
    return entry


@transaction.atomic
def approve_and_settle_task(*, task_id, actor):
    """Only the owning employer can approve delivery. No client amounts accepted.

    Task lock serializes settlement, expense approval and retries. Existing
    approved expenses have already been paid; unused expense cap is refunded.
    Platform revenue is an explicit debit from held employer funds, not a
    second deduction from the worker or a fictitious bank transfer.
    """
    task = Task.objects.select_for_update().filter(pk=task_id, deleted_at__isnull=True).first()
    if task is None or task.employer_user_id != actor.pk:
        raise NotFound("Task not found.")
    if not actor.is_active or not UserRole.objects.filter(user=actor, role__code="EMPLOYER").exists():
        raise PermissionDenied("Only the active task employer may approve delivery.")
    bid = Bid.objects.select_for_update().filter(task=task, status=BidStatus.ACCEPTED).first()
    if bid is None or bid.executor_profile.user_id == actor.pk:
        raise WalletOperationConflict("A valid assigned worker is required.")
    if task.status not in (TaskStatus.SUBMITTED, TaskStatus.APPROVED, TaskStatus.COMPLETED):
        raise WalletOperationConflict("Only submitted delivery can be settled.")
    expected_state = EscrowStatus.RELEASED if task.status == TaskStatus.COMPLETED else EscrowStatus.HELD
    reservation = EscrowReservation.objects.select_for_update().filter(task=task, bid=bid, status=expected_state.value).first()
    if reservation is None:
        raise WalletOperationConflict("Matching escrow reservation not found.")
    claims = ExpenseClaim.objects.filter(escrow_reservation=reservation)
    if claims.filter(status=ExpenseClaimStatus.PENDING).exists():
        raise WalletOperationConflict("Approve or reject pending expense claims before settlement.")
    reimbursed = claims.filter(status=ExpenseClaimStatus.APPROVED).aggregate(value=Sum("amount_irr"))["value"] or 0
    if not 0 <= reimbursed <= reservation.expense_amount:
        raise WalletOperationConflict("Invalid expense reimbursement total.")
    summary = _summary(reservation, reimbursed)
    key = f"task-settlement:{reservation.pk}"
    if task.status == TaskStatus.COMPLETED:
        # Only replay settlements performed by this service, not arbitrary terminal rows.
        if reservation.released_at is None or not task.status_history.filter(to_status=TaskStatus.COMPLETED, metadata__settlement_key=key).exists():
            raise WalletOperationConflict("Task was completed by a different settlement flow.")
        return summary
    if not TaskDelivery.objects.filter(task=task, executor_profile_id=bid.executor_profile_id).exists():
        raise WalletOperationConflict("Recorded delivery evidence is required.")
    if read_verified_held_reservation(task_id=task.pk, bid_id=bid.pk) is None:
        raise WalletOperationConflict("A verified escrow hold is required.")

    worker = get_or_create_wallet(user=bid.executor_profile.user)
    wallets = {w.pk: w for w in Wallet.objects.select_for_update().filter(pk__in=[reservation.wallet_id, worker.pk]).order_by("wallet_id")}
    employer, worker = wallets[reservation.wallet_id], wallets[worker.pk]
    remaining = reservation.amount - reimbursed
    net = summary["worker_labor_paid"]
    fee = summary["total_platform_fee_amount"]
    refund = summary["unused_expenses_refunded"]
    if remaining != net + fee + refund or min(net, fee, refund) < 0:
        raise WalletOperationConflict("Settlement components do not match escrow.")
    if (employer.reserved_balance < remaining or employer.currency_code != reservation.currency_code
            or worker.currency_code != reservation.currency_code
            or worker.available_balance + net > 2**63 - 1
            or employer.available_balance + refund > 2**63 - 1):
        raise WalletOperationConflict("Insufficient held funds or invalid wallet balance/currency.")
    if task.status == TaskStatus.SUBMITTED:
        transition_task_locked(task=task, target=TaskStatus.APPROVED, event="delivery_approved", actor=actor,
                               reason="Employer approved submitted delivery")
    _post(reservation=reservation, wallet=employer, kind=Kind.ESCROW_RELEASE, amount=net,
          available_delta=0, reserved_delta=-net, direction=Direction.DEBIT, key=key, description="Net task labor released")
    _post(reservation=reservation, wallet=worker, kind=Kind.TASK_EARNINGS, amount=net,
          available_delta=net, reserved_delta=0, direction=Direction.CREDIT, key=key, description="Net task labor earnings", linked=False)
    _post(reservation=reservation, wallet=employer, kind=Kind.PLATFORM_FEE, amount=fee,
          available_delta=0, reserved_delta=-fee, direction=Direction.DEBIT, key=key,
          description=f"Platform commission: employer={reservation.employer_fee_amount}, worker={reservation.platform_fee_amount} IRR")
    _post(reservation=reservation, wallet=employer, kind=Kind.ESCROW_REFUND, amount=refund,
          available_delta=refund, reserved_delta=-refund, direction=Direction.CREDIT, key=key, description="Unused purchase budget returned")
    employer.reserved_balance -= remaining
    employer.available_balance += refund
    worker.available_balance += net
    employer.save(update_fields=["reserved_balance", "available_balance", "updated_at"])
    worker.save(update_fields=["available_balance", "updated_at"])
    EscrowSnapshot(EscrowStatus.HELD).transition(EscrowStatus.RELEASED)
    reservation.status = EscrowStatus.RELEASED.value
    reservation.released_at = timezone.now()
    reservation.save(update_fields=["status", "released_at"])
    transition_task_locked(task=task, target=TaskStatus.COMPLETED, event="settlement_confirmed", actor=None,
                           reason="Atomic wallet settlement completed", metadata={"settlement_key": key},
                           financial_event=VerifiedFinancialEvent(state=EscrowStatus.RELEASED, escrow_reference=str(reservation.pk),
                               operation_reference=str(reservation.operation_reference), idempotency_key=key,
                               task_reference=str(task.pk), bid_reference=str(bid.pk)))
    return summary
