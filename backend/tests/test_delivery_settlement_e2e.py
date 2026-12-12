"""AT-06: API integration from bid acceptance to exactly-once settlement."""
from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APITransactionTestCase

from accounts.models import ExecutorProfile, Role, User, UserRole
from execution.models import TaskDelivery
from offers.models import Bid, BidStatus
from payments.hold_gateway import read_verified_held_reservation
from payments.lifecycle import EscrowStatus
from payments.models import (
    EscrowReservation, EscrowSettlement, Wallet, WalletTransaction,
    WalletTransactionType,
)
from tasks.choices import TaskStatus
from tasks.models import Task, TaskCategory, TaskStatusHistory


class DeliverySettlementE2ETests(APITransactionTestCase):
    def setUp(self):
        now = timezone.now()
        employer_role, _ = Role.objects.get_or_create(
            code="EMPLOYER", defaults={"name": "Employer"},
        )
        executor_role, _ = Role.objects.get_or_create(
            code="EXECUTOR", defaults={"name": "Executor"},
        )
        self.employer = User.objects.create_user(
            phone="09123110601", full_name="AT06 Employer",
            phone_verified_at=now,
        )
        self.worker = User.objects.create_user(
            phone="09123110602", full_name="AT06 Executor",
            phone_verified_at=now,
        )
        UserRole.objects.create(user=self.employer, role=employer_role)
        UserRole.objects.create(user=self.worker, role=executor_role)
        self.profile = ExecutorProfile.objects.create(
            user=self.worker,
            verification_status=ExecutorProfile.VerificationStatus.APPROVED,
            profile_status="ACTIVE", approved_at=now,
        )
        category = TaskCategory.objects.create(name="AT06 delivery")
        self.task = Task.objects.create(
            employer_user=self.employer, category=category,
            title="AT06 delivery task", description="Deliver the agreed work.",
            status=TaskStatus.OPEN, published_at=now,
            estimated_duration_minutes=60, wage_budget_amount=800_000,
            item_cost_cap_amount=100_000, currency_code="IRR",
            receipt_required=False,
            execution_window_start_at=now + timedelta(days=1),
            execution_window_end_at=now + timedelta(days=2),
            proposal_deadline_at=now + timedelta(hours=12),
            delivery_criteria="Submit the completed work.",
        )
        self.bid = Bid.objects.create(
            task=self.task, executor_profile=self.profile,
            proposed_wage_amount=400_000, proposed_duration_minutes=60,
            message="I can complete the work.", status=BidStatus.ACTIVE,
        )
        self.wallet = Wallet.objects.create(
            user=self.employer, currency_code="IRR",
            available_balance=2_000_000, reserved_balance=0,
        )
        self.approve_url = f"/api/employer/tasks/{self.task.pk}/approve-delivery/"
        self.delivery_url = f"/api/executor/tasks/{self.task.pk}/delivery/"

    def _approve(self, key):
        return self.client.post(
            self.approve_url, {}, format="json", HTTP_IDEMPOTENCY_KEY=key,
        )

    def test_delivery_approval_releases_escrow_exactly_once(self):
        # Only the initial OPEN task, active bid, roles and balance are fixtures.
        # All subsequent state transitions and financial writes use real APIs.
        self.client.force_authenticate(user=self.employer)
        accepted = self.client.post(
            f"/api/offers/employer/bids/{self.bid.pk}/accept/",
            {}, format="json", HTTP_IDEMPOTENCY_KEY="at06-accept-001",
        )
        self.assertEqual(accepted.status_code, 200, accepted.data)
        self.task.refresh_from_db()
        self.bid.refresh_from_db()
        self.wallet.refresh_from_db()
        reservation = EscrowReservation.objects.get(task=self.task, bid=self.bid)
        self.assertEqual(self.task.status, TaskStatus.ASSIGNED)
        self.assertEqual(self.bid.status, BidStatus.ACCEPTED)
        self.assertEqual(reservation.status, EscrowStatus.HELD.value)
        self.assertEqual(reservation.amount, 540_000)
        self.assertEqual(self.wallet.available_balance, 1_460_000)
        self.assertEqual(self.wallet.reserved_balance, 540_000)
        self.assertIsNotNone(read_verified_held_reservation(
            task_id=self.task.pk, bid_id=self.bid.pk,
        ))
        self.assertEqual(WalletTransaction.objects.filter(
            task=self.task, transaction_type=WalletTransactionType.ESCROW_RESERVATION,
        ).count(), 1)

        self.client.force_authenticate(user=self.worker)
        started = self.client.post(
            f"/api/tasks/{self.task.pk}/start/", {}, format="json",
        )
        self.assertEqual(started.status_code, 200, started.data)
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, TaskStatus.IN_PROGRESS)

        # No delivery yet: approval cannot release money.
        self.client.force_authenticate(user=self.employer)
        premature = self._approve("at06-premature-001")
        self.assertEqual(premature.status_code, 409, premature.data)
        self.wallet.refresh_from_db()
        reservation.refresh_from_db()
        self.assertEqual(self.wallet.reserved_balance, 540_000)
        self.assertEqual(reservation.status, EscrowStatus.HELD.value)
        self.assertFalse(EscrowSettlement.objects.filter(reservation=reservation).exists())

        self.client.force_authenticate(user=self.worker)
        submitted = self.client.post(self.delivery_url, {
            "summary": "Completed the agreed work.",
            "evidence_urls": ["https://example.com/at06-delivery"],
        }, format="json")
        self.assertEqual(submitted.status_code, 201, submitted.data)
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, TaskStatus.SUBMITTED)
        delivery = TaskDelivery.objects.get(task=self.task)
        self.assertEqual(str(delivery.pk), submitted.data["delivery_id"])
        self.assertEqual(delivery.executor_profile_id, self.profile.pk)
        self.assertEqual(TaskStatusHistory.objects.get(
            task=self.task, to_status=TaskStatus.SUBMITTED,
        ).metadata["evidence_reference"], str(delivery.pk))

        self.client.force_authenticate(user=self.employer)
        visible = self.client.get(f"/api/employer/tasks/{self.task.pk}/delivery/")
        self.assertEqual(visible.status_code, 200, visible.data)
        self.assertEqual(visible.data["delivery_id"], str(delivery.pk))
        self.assertEqual(visible.data["summary"], delivery.summary)
        self.assertEqual(visible.data["evidence_urls"], delivery.evidence_urls)

        settled = self._approve("at06-settle-001")
        self.assertEqual(settled.status_code, 200, settled.data)
        expected = {
            "task_status": TaskStatus.COMPLETED,
            "escrow_status": EscrowStatus.RELEASED.value,
            "currency_code": "IRR", "reserved_amount": 540_000,
            "worker_labor_paid": 380_000, "expenses_reimbursed": 0,
            "unused_expenses_refunded": 100_000,
            "employer_fee_amount": 40_000, "worker_fee_amount": 20_000,
            "total_platform_fee_amount": 60_000,
            "worker_total_received": 380_000, "employer_total_paid": 440_000,
        }
        for field, value in expected.items():
            with self.subTest(field=field):
                self.assertEqual(settled.data[field], value)

        self.task.refresh_from_db()
        reservation.refresh_from_db()
        self.wallet.refresh_from_db()
        worker_wallet = Wallet.objects.get(user=self.worker)
        self.assertEqual(self.task.status, TaskStatus.COMPLETED)
        self.assertEqual(reservation.status, EscrowStatus.RELEASED.value)
        self.assertIsNotNone(reservation.released_at)
        self.assertIsNotNone(reservation.settled_at)
        self.assertEqual(self.wallet.available_balance, 1_560_000)
        self.assertEqual(self.wallet.reserved_balance, 0)
        self.assertEqual(worker_wallet.available_balance, 380_000)
        self.assertEqual(worker_wallet.reserved_balance, 0)

        settlement = EscrowSettlement.objects.get(reservation=reservation)
        self.assertEqual(settlement.strategy, EscrowSettlement.Strategy.EMPLOYER_APPROVAL)
        self.assertEqual(settlement.held_amount, 540_000)
        self.assertEqual(settlement.released_amount, 440_000)
        self.assertEqual(settlement.refunded_amount, 100_000)
        self.assertEqual(settlement.worker_credit_amount, 380_000)
        self.assertEqual(settlement.platform_fee_amount, 60_000)
        self.assertEqual(settlement.created_by_user_id, self.employer.pk)
        ledger = WalletTransaction.objects.filter(task=self.task)
        for kind, amount in (
            (WalletTransactionType.ESCROW_RELEASE, 380_000),
            (WalletTransactionType.TASK_EARNINGS, 380_000),
            (WalletTransactionType.PLATFORM_FEE, 60_000),
            (WalletTransactionType.ESCROW_REFUND, 100_000),
        ):
            with self.subTest(transaction_type=kind):
                self.assertEqual(ledger.filter(transaction_type=kind).count(), 1)
                self.assertEqual(ledger.get(transaction_type=kind).amount, amount)
        history = TaskStatusHistory.objects.filter(task=self.task)
        for state in (TaskStatus.FUNDING_PENDING, TaskStatus.ASSIGNED,
                      TaskStatus.IN_PROGRESS, TaskStatus.SUBMITTED,
                      TaskStatus.APPROVED, TaskStatus.COMPLETED):
            self.assertEqual(history.filter(to_status=state).count(), 1)
        self.assertEqual(history.get(to_status=TaskStatus.COMPLETED).metadata[
            "settlement_reference"
        ], str(settlement.pk))

        # Same key replays the success; a different key cannot settle again.
        ledger_ids = set(ledger.values_list("pk", flat=True))
        history_ids = set(history.values_list("pk", flat=True))
        replay = self._approve("at06-settle-001")
        self.assertEqual(replay.status_code, 200, replay.data)
        self.assertEqual(replay.data, settled.data)
        duplicate = self._approve("at06-settle-002")
        self.assertEqual(duplicate.status_code, 409, duplicate.data)
        self.assertEqual(set(ledger.values_list("pk", flat=True)), ledger_ids)
        self.assertEqual(set(history.values_list("pk", flat=True)), history_ids)
        self.assertEqual(EscrowSettlement.objects.filter(reservation=reservation).count(), 1)
        self.wallet.refresh_from_db()
        worker_wallet.refresh_from_db()
        reservation.refresh_from_db()
        self.task.refresh_from_db()
        self.assertEqual(self.wallet.available_balance, 1_560_000)
        self.assertEqual(self.wallet.reserved_balance, 0)
        self.assertEqual(worker_wallet.available_balance, 380_000)
        self.assertEqual(worker_wallet.reserved_balance, 0)
        self.assertEqual(reservation.status, EscrowStatus.RELEASED.value)
        self.assertEqual(self.task.status, TaskStatus.COMPLETED)
