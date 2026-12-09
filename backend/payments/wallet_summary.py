"""Read a coherent, labor/expense/commission breakdown of held wallet funds."""
from django.db import transaction
from django.db.models import Sum

from .expense_models import ExpenseClaim, ExpenseClaimStatus
from .lifecycle import EscrowStatus
from .models import EscrowReservation, Wallet
from .services import get_or_create_wallet


@transaction.atomic
def get_wallet_summary(*, user):
    wallet = get_or_create_wallet(user=user)
    # Writers lock the wallet before posting a hold, approving an expense or
    # settling delivery. Do not lock tasks/reservations here (reverse order).
    wallet = Wallet.objects.select_for_update().get(pk=wallet.pk)
    held = EscrowReservation.objects.filter(
        wallet=wallet,
        status__in=(EscrowStatus.HELD.value, EscrowStatus.DISPUTED.value),
    )
    disputed = held.filter(status=EscrowStatus.DISPUTED.value)
    amounts = held.aggregate(
        labor=Sum("labor_amount"), expenses=Sum("expense_amount"),
        employer_fee=Sum("employer_fee_amount"),
    )
    # Aggregate claims separately: joining claims to reservations would count
    # wages and commissions more than once for reservations with many receipts.
    reimbursed = ExpenseClaim.objects.filter(
        escrow_reservation__in=held, status=ExpenseClaimStatus.APPROVED,
    ).aggregate(value=Sum("amount_irr"))["value"] or 0
    disputed_amounts = disputed.aggregate(
        labor=Sum("labor_amount"), expenses=Sum("expense_amount"),
        employer_fee=Sum("employer_fee_amount"),
    )
    disputed_reimbursed = ExpenseClaim.objects.filter(
        escrow_reservation__in=disputed, status=ExpenseClaimStatus.APPROVED,
    ).aggregate(value=Sum("amount_irr"))["value"] or 0
    wallet.reserved_disputed_amount = int(
        (disputed_amounts["labor"] or 0)
        + (disputed_amounts["expenses"] or 0)
        + (disputed_amounts["employer_fee"] or 0)
        - disputed_reimbursed
    )
    wallet.reserved_labor_amount = int(amounts["labor"] or 0)
    wallet.reserved_expense_amount = int((amounts["expenses"] or 0) - reimbursed)
    wallet.reserved_employer_fee_amount = int(amounts["employer_fee"] or 0)
    wallet.reserved_task_budget = wallet.reserved_labor_amount + wallet.reserved_expense_amount
    # Do not silently classify legacy/unmatched/partially settled holds as wages.
    wallet.reserved_unclassified_amount = (
        wallet.reserved_balance - wallet.reserved_task_budget - wallet.reserved_employer_fee_amount
    )
    wallet.balance_excluding_reserved_employer_fee = (
        wallet.total_balance - wallet.reserved_employer_fee_amount
    )
    return wallet
