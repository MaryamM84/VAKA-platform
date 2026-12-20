"""Transactional dispute opening, evidence handling and referee workflow."""
from django.core.files.storage import FileSystemStorage
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied

from accounts.models import UserRole
from execution.models import TaskDelivery
from offers.models import Bid, BidStatus
from payments.hold_gateway import (
    read_verified_disputed_reservation,
    read_verified_held_reservation,
)
from payments.lifecycle import EscrowSnapshot, EscrowStatus, VerifiedFinancialEvent
from payments.models import EscrowReservation
from payments.services import WalletOperationConflict
from tasks.choices import TaskStatus
from tasks.lifecycle import transition_task_locked
from tasks.models import Task

from .dispute_lifecycle import DisputeSnapshot, DisputeStatus
from .evidence import (
    MAX_EVIDENCE_FILES, new_evidence_key, private_evidence_storage,
    safe_evidence_filename,
)
from .models import Dispute, DisputeEvidence, DisputeStatusHistory


def is_arbiter(*, user):
    return bool(
        user and user.is_authenticated and user.is_active
        and UserRole.objects.filter(user_id=user.pk, role__code="ARBITER").exists()
    )


def require_arbiter(*, user):
    if not is_arbiter(user=user):
        raise PermissionDenied("An active user with the ARBITER role is required.")


def _accepted_bid(*, task, lock=False):
    queryset = Bid.objects.select_related("executor_profile", "executor_profile__user")
    if lock:
        queryset = queryset.select_for_update()
    return queryset.filter(task=task, status=BidStatus.ACCEPTED).first()


def is_task_party(*, task, user, bid=None):
    if user is None or not user.is_authenticated or not user.is_active:
        return False
    if task.employer_user_id == user.pk:
        return UserRole.objects.filter(user_id=user.pk, role__code="EMPLOYER").exists()
    bid = bid or _accepted_bid(task=task)
    return bool(
        bid and bid.executor_profile.user_id == user.pk
        and UserRole.objects.filter(user_id=user.pk, role__code="EXECUTOR").exists()
    )


def _save_evidence(*, dispute, actor, evidence_files, storage, saved_keys):
    existing_count = dispute.evidence.count()
    if existing_count + len(evidence_files) > MAX_EVIDENCE_FILES:
        raise WalletOperationConflict(
            f"A dispute may contain at most {MAX_EVIDENCE_FILES} evidence files."
        )
    rows = []
    for upload, mime_type, extension in evidence_files:
        key = new_evidence_key(
            task_id=dispute.task_id, dispute_id=dispute.pk, extension=extension,
        )
        saved_key = storage.save(key, upload)
        saved_keys.append(saved_key)
        rows.append(DisputeEvidence(
            dispute=dispute,
            uploaded_by_user=actor,
            storage_key=saved_key,
            file_name=safe_evidence_filename(upload.name),
            mime_type=mime_type,
            size_bytes=upload.size,
        ))
    return DisputeEvidence.objects.bulk_create(rows)


def open_dispute(
    *, task_id, actor, subject, reason_code, description, evidence_files=None,
):
    """Open one dispute, lock its escrow and transition the task atomically."""
    evidence_files = evidence_files or []
    if not actor or not actor.is_authenticated or not actor.is_active:
        raise PermissionDenied("An active authenticated task party is required.")

    storage = private_evidence_storage()
    saved_keys = []
    try:
        with transaction.atomic():
            task = (
                Task.objects.select_for_update()
                .filter(pk=task_id, deleted_at__isnull=True)
                .first()
            )
            if task is None:
                raise NotFound("Task not found.")

            if task.status != TaskStatus.SUBMITTED:
                raise WalletOperationConflict(
                    "A dispute can only be opened after delivery has been submitted."
                )

            bid = _accepted_bid(task=task, lock=True)
            if bid is None:
                raise WalletOperationConflict("An accepted executor is required.")
            if not TaskDelivery.objects.filter(
                task=task, executor_profile_id=bid.executor_profile_id,
            ).exists():
                raise WalletOperationConflict("Submitted delivery evidence is required.")

            if not is_task_party(task=task, user=actor, bid=bid):
                raise NotFound("Task not found.")

            if Dispute.objects.filter(task=task).exists():
                raise WalletOperationConflict("A dispute has already been opened for this task.")

            # Pending purchase claims must be resolved before dispute opening.
            # Once the escrow is locked, purchase claims cannot move funds.
            from payments.expense_models import ExpenseClaim, ExpenseClaimStatus
            if ExpenseClaim.objects.filter(
                task=task, status=ExpenseClaimStatus.PENDING,
            ).exists():
                raise WalletOperationConflict(
                    "Resolve all pending purchase receipt claims before opening a dispute."
                )

            reservation = (
                EscrowReservation.objects.select_for_update()
                .filter(task=task, bid=bid, status=EscrowStatus.HELD.value)
                .first()
            )
            if reservation is None or read_verified_held_reservation(
                task_id=task.pk, bid_id=bid.pk,
            ) is None:
                raise WalletOperationConflict(
                    "A verified held escrow reservation is required to open a dispute."
                )

            EscrowSnapshot(EscrowStatus.HELD).transition(EscrowStatus.DISPUTED)
            dispute = Dispute(
                task=task,
                escrow_reservation=reservation,
                opened_by_user=actor,
                subject=subject,
                reason_code=reason_code,
                description=description,
                currency_code=reservation.currency_code,
            )
            dispute.full_clean()
            dispute.save(force_insert=True)

            reservation.status = EscrowStatus.DISPUTED.value
            reservation.save(update_fields=["status"])

            _save_evidence(
                dispute=dispute, actor=actor, evidence_files=evidence_files,
                storage=storage, saved_keys=saved_keys,
            )

            DisputeStatusHistory.objects.create(
                dispute=dispute,
                from_status=None,
                to_status=DisputeStatus.OPEN.value,
                changed_by_user=actor,
                reason="Dispute opened by a task party.",
                metadata={
                    "opened_by_user_id": str(actor.pk),
                    "lock_operation_reference": str(dispute.lock_operation_reference),
                },
            )

            transition_task_locked(
                task=task,
                target=TaskStatus.DISPUTED,
                event="dispute_opened",
                actor=actor,
                reason="A task party opened a dispute; escrow was locked.",
                metadata={"dispute_reference": str(dispute.pk)},
                financial_event=VerifiedFinancialEvent(
                    state=EscrowStatus.DISPUTED,
                    escrow_reference=str(reservation.pk),
                    operation_reference=str(dispute.lock_operation_reference),
                    idempotency_key=f"dispute-lock:{dispute.pk}",
                    task_reference=str(task.pk),
                    bid_reference=str(bid.pk),
                ),
            )
            from notifications.services import notify_dispute_opened
            notify_dispute_opened(dispute, bid=bid, actor=actor)
            return dispute
    except Exception:
        # Private file storage is not part of the database transaction.
        for key in saved_keys:
            try:
                storage.delete(key)
            except OSError:
                pass
        raise


def get_dispute_for_actor(*, task_id, dispute_id, actor):
    dispute = (
        Dispute.objects.select_related(
            "task", "task__employer_user", "escrow_reservation",
            "opened_by_user", "decided_by_user",
        )
        .prefetch_related("evidence", "status_history")
        .filter(task_id=task_id, pk=dispute_id)
        .first()
    )
    if dispute is None:
        raise NotFound("Dispute not found.")
    if is_arbiter(user=actor):
        return dispute
    bid = _accepted_bid(task=dispute.task)
    if not is_task_party(task=dispute.task, user=actor, bid=bid):
        raise NotFound("Dispute not found.")
    return dispute


def list_disputes_for_task(*, task_id, actor):
    task = get_object_or_404(Task, pk=task_id, deleted_at__isnull=True)
    if not is_arbiter(user=actor) and not is_task_party(task=task, user=actor):
        raise NotFound("Task not found.")
    return Dispute.objects.filter(task=task).select_related(
        "task", "escrow_reservation", "opened_by_user", "decided_by_user",
    ).prefetch_related("evidence", "status_history")


def add_dispute_evidence(*, task_id, dispute_id, actor, evidence_files):
    storage = private_evidence_storage()
    saved_keys = []
    try:
        with transaction.atomic():
            task = (
                Task.objects.select_for_update()
                .filter(pk=task_id, deleted_at__isnull=True)
                .first()
            )
            if task is None:
                raise NotFound("Task not found.")
            dispute = Dispute.objects.select_for_update().filter(
                task=task, pk=dispute_id,
            ).first()
            if dispute is None:
                raise NotFound("Dispute not found.")
            bid = _accepted_bid(task=task, lock=True)
            if not is_task_party(task=task, user=actor, bid=bid):
                raise NotFound("Dispute not found.")
            if dispute.status not in (
                DisputeStatus.OPEN.value, DisputeStatus.UNDER_REVIEW.value,
            ):
                raise WalletOperationConflict("Evidence can no longer be added to this dispute.")
            if task.status != TaskStatus.DISPUTED:
                raise WalletOperationConflict("The task is no longer in dispute.")
            rows = _save_evidence(
                dispute=dispute, actor=actor, evidence_files=evidence_files,
                storage=storage, saved_keys=saved_keys,
            )
            return rows
    except Exception:
        for key in saved_keys:
            try:
                storage.delete(key)
            except OSError:
                pass
        raise


@transaction.atomic
def start_dispute_review(*, dispute_id, actor):
    require_arbiter(user=actor)
    task_id = Dispute.objects.filter(pk=dispute_id).values_list("task_id", flat=True).first()
    if task_id is None:
        raise NotFound("Dispute not found.")
    task = Task.objects.select_for_update().get(pk=task_id)
    dispute = Dispute.objects.select_for_update().get(pk=dispute_id)
    if task.status != TaskStatus.DISPUTED or dispute.escrow_reservation.status != EscrowStatus.DISPUTED.value:
        raise WalletOperationConflict("The task and escrow must remain dispute-locked.")
    if dispute.status != DisputeStatus.OPEN.value:
        raise WalletOperationConflict("Only an OPEN dispute can enter review.")
    DisputeSnapshot(DisputeStatus.OPEN).transition(DisputeStatus.UNDER_REVIEW)
    dispute.status = DisputeStatus.UNDER_REVIEW.value
    dispute.save(update_fields=["status", "updated_at"])
    DisputeStatusHistory.objects.create(
        dispute=dispute,
        from_status=DisputeStatus.OPEN.value,
        to_status=DisputeStatus.UNDER_REVIEW.value,
        changed_by_user=actor,
        reason="Arbiter started dispute review.",
        metadata={},
    )
    return dispute


@transaction.atomic
def close_dispute(*, dispute_id, actor):
    require_arbiter(user=actor)
    task_id = Dispute.objects.filter(pk=dispute_id).values_list("task_id", flat=True).first()
    if task_id is None:
        raise NotFound("Dispute not found.")
    task = Task.objects.select_for_update().get(pk=task_id)
    dispute = Dispute.objects.select_for_update().select_related("escrow_reservation").get(pk=dispute_id)
    if dispute.status != DisputeStatus.DECIDED.value:
        raise WalletOperationConflict("Only a DECIDED dispute can be closed.")
    if (
        task.status not in (TaskStatus.COMPLETED, TaskStatus.CANCELLED)
        or dispute.escrow_reservation.status not in (
            EscrowStatus.RELEASED.value,
            EscrowStatus.REFUNDED.value,
            EscrowStatus.PARTIALLY_SETTLED.value,
        )
    ):
        raise WalletOperationConflict("Task and escrow must be in a final settlement state.")
    from payments.models import EscrowSettlement
    if not EscrowSettlement.objects.filter(reservation=dispute.escrow_reservation).exists():
        raise WalletOperationConflict("A recorded escrow settlement is required before closing.")
    DisputeSnapshot(DisputeStatus.DECIDED).transition(DisputeStatus.CLOSED)
    old_status = dispute.status
    dispute.status = DisputeStatus.CLOSED.value
    dispute.closed_at = timezone.now()
    dispute.save(update_fields=["status", "closed_at", "updated_at"])
    DisputeStatusHistory.objects.create(
        dispute=dispute,
        from_status=old_status,
        to_status=DisputeStatus.CLOSED.value,
        changed_by_user=actor,
        reason="Arbiter closed the settled dispute.",
        metadata={"task_status": task.status},
    )
    return dispute
