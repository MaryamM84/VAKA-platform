"""End-to-end tests for dispute locking, referee decisions and escrow strategies."""
from datetime import timedelta
from io import BytesIO
from tempfile import TemporaryDirectory

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.test import APITransactionTestCase

from accounts.models import ExecutorProfile, Role, User, UserRole
from execution.models import TaskDelivery
from offers.models import Bid, BidStatus
from payments.lifecycle import EscrowStatus
from payments.models import (
    EscrowReservation, EscrowSettlement, Wallet, WalletTransaction,
    WalletTransactionType,
)
from payments.services import reserve_funds_for_bid
from reviews.models import Dispute, DisputeEvidence, DisputeStatusHistory
from tasks.choices import TaskStatus
from tasks.models import Task, TaskCategory


class DisputeSettlementAPITests(APITransactionTestCase):
    def setUp(self):
        self.temp_dir = TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        override = override_settings(PRIVATE_MEDIA_ROOT=self.temp_dir.name)
        override.enable()
        self.addCleanup(override.disable)

        now = timezone.now()
        self.employer_role, _ = Role.objects.get_or_create(
            code="EMPLOYER", defaults={"name": "Employer"},
        )
        self.executor_role, _ = Role.objects.get_or_create(
            code="EXECUTOR", defaults={"name": "Executor"},
        )
        self.arbiter_role, _ = Role.objects.get_or_create(
            code="ARBITER", defaults={"name": "Platform Arbiter"},
        )

        self.employer = User.objects.create_user(
            phone="09128880001", full_name="Dispute Employer",
            phone_verified_at=now,
        )
        self.worker = User.objects.create_user(
            phone="09128880002", full_name="Dispute Worker",
            phone_verified_at=now,
        )
        self.arbiter = User.objects.create_user(
            phone="09128880003", full_name="Dispute Arbiter",
            phone_verified_at=now,
        )
        self.outsider = User.objects.create_user(
            phone="09128880004", full_name="Outsider",
            phone_verified_at=now,
        )
        UserRole.objects.create(user=self.employer, role=self.employer_role)
        UserRole.objects.create(user=self.worker, role=self.executor_role)
        UserRole.objects.create(user=self.arbiter, role=self.arbiter_role)

        self.profile = ExecutorProfile.objects.create(
            user=self.worker,
            verification_status=ExecutorProfile.VerificationStatus.APPROVED,
            profile_status="ACTIVE",
        )
        category = TaskCategory.objects.create(name="Dispute test category")
        self.task = Task.objects.create(
            employer_user=self.employer,
            category=category,
            title="Disputed delivery",
            description="A task used to test the dispute workflow.",
            status=TaskStatus.SUBMITTED,
            estimated_duration_minutes=60,
            wage_budget_amount=500_000,
            item_cost_cap_amount=100_000,
            receipt_required=True,
            currency_code="IRR",
            execution_window_start_at=now - timedelta(hours=2),
            execution_window_end_at=now + timedelta(days=1),
            proposal_deadline_at=now - timedelta(days=1),
            delivery_criteria="Submit the completed work.",
        )
        self.bid = Bid.objects.create(
            task=self.task,
            executor_profile=self.profile,
            proposed_wage_amount=400_000,
            proposed_duration_minutes=60,
            message="I will complete the work.",
            status=BidStatus.ACTIVE,
        )
        self.employer_wallet = Wallet.objects.create(
            user=self.employer, currency_code="IRR",
            available_balance=2_000_000, reserved_balance=0,
        )
        self.reservation, _event = reserve_funds_for_bid(
            employer=self.employer, task=self.task, bid=self.bid,
            idempotency_key="dispute-test-reservation",
        )
        self.bid.status = BidStatus.ACCEPTED
        self.bid.save(update_fields=["status", "updated_at"])
        self.delivery = TaskDelivery.objects.create(
            task=self.task, executor_profile=self.profile,
            summary="The final work has been delivered.",
            evidence_urls=["https://example.com/final-delivery"],
        )

        self.task_disputes_url = f"/api/tasks/{self.task.pk}/disputes/"
        self.arbiter_url = "/api/arbiter/disputes/"
        self.client.force_authenticate(user=self.worker)

    def _open_dispute(self, *, client=None, format="json", payload=None):
        client = client or self.client
        payload = payload or {
            "subject": "Delivery quality issue",
            "reason_code": "QUALITY",
            "description": "The delivered work does not meet the agreed quality criteria.",
        }
        return client.post(self.task_disputes_url, payload, format=format)

    def _start_review(self, dispute_id):
        self.client.force_authenticate(user=self.arbiter)
        return self.client.post(
            f"{self.arbiter_url}{dispute_id}/start-review/", {}, format="json",
        )

    def _decide(self, dispute_id, decision, key, **amounts):
        payload = {
            "decision": decision,
            "decision_reason": "The submitted evidence has been reviewed and a reasoned decision recorded.",
            **amounts,
        }
        return self.client.post(
            f"{self.arbiter_url}{dispute_id}/decision/",
            payload, format="json", HTTP_IDEMPOTENCY_KEY=key,
        )

    def test_worker_opens_dispute_and_escrow_is_locked(self):
        response = self._open_dispute()
        self.assertEqual(response.status_code, 201, response.data)
        self.task.refresh_from_db()
        self.reservation.refresh_from_db()
        self.assertEqual(self.task.status, TaskStatus.DISPUTED)
        self.assertEqual(self.reservation.status, EscrowStatus.DISPUTED.value)
        self.assertIsNone(self.reservation.settled_at)
        self.assertIsNone(self.reservation.released_at)
        self.assertEqual(Dispute.objects.count(), 1)
        self.assertEqual(
            DisputeStatusHistory.objects.get(dispute_id=response.data["dispute_id"]).to_status,
            "OPEN",
        )
        from payments.hold_gateway import read_verified_held_reservation, read_verified_disputed_reservation
        self.assertIsNone(read_verified_held_reservation(
            task_id=self.task.pk, bid_id=self.bid.pk,
        ))
        self.assertIsNotNone(read_verified_disputed_reservation(
            task_id=self.task.pk, bid_id=self.bid.pk,
        ))
        self.employer_wallet.refresh_from_db()
        self.assertEqual(self.employer_wallet.reserved_balance, self.reservation.amount)

    def test_only_task_parties_can_open_or_read_dispute(self):
        self.client.force_authenticate(user=self.outsider)
        self.assertEqual(self._open_dispute().status_code, 404)

        self.client.force_authenticate(user=self.employer)
        opened = self._open_dispute()
        self.assertEqual(opened.status_code, 201, opened.data)

        self.client.force_authenticate(user=self.worker)
        worker_mine = self.client.get("/api/disputes/mine/")
        self.assertEqual(worker_mine.status_code, 200, worker_mine.data)
        self.assertEqual(worker_mine.data["count"], 1)
        self.assertEqual(worker_mine.data["summary"]["open"], 1)
        self.assertEqual(worker_mine.data["summary"]["total"], 1)

        self.client.force_authenticate(user=self.employer)
        employer_mine = self.client.get("/api/disputes/mine/?status=OPEN")
        self.assertEqual(employer_mine.status_code, 200, employer_mine.data)
        self.assertEqual(employer_mine.data["count"], 1)

        self.client.force_authenticate(user=self.outsider)
        outsider_mine = self.client.get("/api/disputes/mine/")
        self.assertEqual(outsider_mine.status_code, 200, outsider_mine.data)
        self.assertEqual(outsider_mine.data["count"], 0)
        self.assertEqual(self.client.get(self.task_disputes_url).status_code, 404)
        self.assertEqual(
            self.client.get(
                f"{self.task_disputes_url}{opened.data['dispute_id']}/",
            ).status_code,
            404,
        )

    def test_open_dispute_requires_submitted_delivery_and_funded_escrow(self):
        self.task.status = TaskStatus.IN_PROGRESS
        self.task.save(update_fields=["status"])
        self.assertEqual(self._open_dispute().status_code, 409)
        self.assertEqual(Dispute.objects.count(), 0)

    def test_wallet_summary_classifies_dispute_locked_funds(self):
        opened = self._open_dispute()
        self.assertEqual(opened.status_code, 201, opened.data)
        self.client.force_authenticate(user=self.employer)
        response = self.client.get("/api/wallet/summary/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["reserved_disputed_amount"], self.reservation.amount)
        self.assertEqual(response.data["reserved_balance"], self.reservation.amount)

    def test_pending_purchase_claim_blocks_dispute_opening(self):
        from payments.expense_models import ExpenseClaim, ExpenseClaimStatus

        ExpenseClaim.objects.create(
            task=self.task,
            escrow_reservation=self.reservation,
            executor_profile=self.profile,
            amount_irr=10_000,
            currency_code="IRR",
            description="Pending purchase receipt",
            status=ExpenseClaimStatus.PENDING,
        )
        response = self._open_dispute()
        self.assertEqual(response.status_code, 409, response.data)
        self.task.refresh_from_db()
        self.reservation.refresh_from_db()
        self.assertEqual(self.task.status, TaskStatus.SUBMITTED)
        self.assertEqual(self.reservation.status, EscrowStatus.HELD.value)

    def test_aged_disputed_escrow_cannot_be_settled_by_employer_approval(self):
        opened = self._open_dispute()

        self.assertEqual(opened.status_code, 201, opened.data)

        # Simulate an old escrow hold.
        # The current EscrowReservation model has no expires_at field.
        old_time = timezone.now() - timedelta(days=30)

        EscrowReservation.objects.filter(
            pk=self.reservation.pk,
        ).update(
            created_at=old_time,
            held_at=old_time,
        )

        self.reservation.refresh_from_db()

        self.assertEqual(
            self.reservation.status,
            EscrowStatus.DISPUTED.value,
        )

        self.client.force_authenticate(user=self.employer)

        self.employer_wallet.refresh_from_db()

        available_before = self.employer_wallet.available_balance
        reserved_before = self.employer_wallet.reserved_balance

        ledger_count_before = WalletTransaction.objects.filter(
            escrow_reservation=self.reservation,
        ).count()

        response = self.client.post(
            f"/api/employer/tasks/{self.task.pk}/approve-delivery/",
            {},
            format="json",
            HTTP_IDEMPOTENCY_KEY="aged-disputed-escrow-attempt",
        )

        self.assertEqual(response.status_code, 409, response.data)

        self.task.refresh_from_db()
        self.reservation.refresh_from_db()
        self.employer_wallet.refresh_from_db()

        self.assertEqual(self.task.status, TaskStatus.DISPUTED)
        self.assertEqual(
            self.reservation.status,
            EscrowStatus.DISPUTED.value,
        )

        self.assertIsNone(self.reservation.released_at)
        self.assertIsNone(self.reservation.settled_at)

        self.assertEqual(
            self.employer_wallet.available_balance,
            available_before,
        )
        self.assertEqual(
            self.employer_wallet.reserved_balance,
            reserved_before,
        )

        self.assertEqual(
            WalletTransaction.objects.filter(
                escrow_reservation=self.reservation,
            ).count(),
            ledger_count_before,
        )

        self.assertFalse(
            EscrowSettlement.objects.filter(
                reservation=self.reservation,
            ).exists()
        )

    def test_employer_can_read_delivery_but_outsider_cannot(self):
        self.client.force_authenticate(user=self.employer)
        response = self.client.get(f"/api/employer/tasks/{self.task.pk}/delivery/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["summary"], self.delivery.summary)
        self.client.force_authenticate(user=self.outsider)
        self.assertEqual(
            self.client.get(f"/api/employer/tasks/{self.task.pk}/delivery/").status_code,
            403,
        )

    def test_private_evidence_can_be_uploaded_and_downloaded_by_parties(self):
        image_bytes = BytesIO()
        Image.new("RGB", (20, 20), "white").save(image_bytes, format="PNG")
        evidence_file = SimpleUploadedFile(
            "proof.png", image_bytes.getvalue(), content_type="image/png",
        )
        response = self._open_dispute(
            format="multipart",
            payload={
                "subject": "Evidence-backed quality issue",
                "reason_code": "QUALITY",
                "description": "The final output does not match the approved design.",
                "evidence": [evidence_file],
            },
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(len(response.data["evidence"]), 1)
        self.assertEqual(DisputeEvidence.objects.count(), 1)
        evidence_url = response.data["evidence"][0]["url"]
        from urllib.parse import urlsplit
        path = urlsplit(evidence_url).path
        download = self.client.get(path)
        self.assertEqual(download.status_code, 200)
        self.assertEqual(download["Cache-Control"], "private, no-store")
        download.close()

        self.client.force_authenticate(user=self.outsider)
        self.assertEqual(self.client.get(path).status_code, 404)

    def test_arbiter_can_view_private_purchase_receipts_for_a_disputed_task(self):
        from django.core.files.base import ContentFile
        from payments.expense_models import ExpenseClaim, ExpenseClaimStatus, ExpenseReceipt
        from payments.expense_receipts import private_receipt_storage

        claim = ExpenseClaim.objects.create(
            task=self.task,
            escrow_reservation=self.reservation,
            executor_profile=self.profile,
            amount_irr=10_000,
            currency_code="IRR",
            description="Rejected purchase receipt retained for the case file.",
            status=ExpenseClaimStatus.REJECTED,
            rejection_reason="The receipt did not match the approved purchase.",
            reviewed_by_user=self.employer,
            reviewed_at=timezone.now(),
        )
        storage = private_receipt_storage()
        key = storage.save(
            f"expense-receipts/{self.task.pk}/{claim.pk}/receipt.png",
            ContentFile(b"private receipt test"),
        )
        receipt = ExpenseReceipt.objects.create(
            claim=claim, storage_key=key,
            mime_type="image/png", size_bytes=19,
        )
        opened = self._open_dispute()
        self.assertEqual(opened.status_code, 201, opened.data)

        self.client.force_authenticate(user=self.arbiter)
        detail = self.client.get(f"{self.arbiter_url}{opened.data['dispute_id']}/")
        self.assertEqual(detail.status_code, 200, detail.data)
        self.assertEqual(len(detail.data["purchase_receipt_claims"]), 1)
        receipt_url = detail.data["purchase_receipt_claims"][0]["receipts"][0]["url"]
        from urllib.parse import urlsplit
        download = self.client.get(urlsplit(receipt_url).path)
        self.assertEqual(download.status_code, 200)
        self.assertEqual(download["Cache-Control"], "private, no-store")
        download.close()

    def test_dispute_text_round_trips_through_party_and_arbiter_search(self):
        subject = 'Tom & Jerry "Test"'
        description = "Receipt from O'Brien for <strong>Test</strong>."
        opened = self._open_dispute(payload={
            "subject": subject, "description": description, "reason_code": "QUALITY",
        })
        self.assertEqual(opened.status_code, 201, opened.data)
        for user, url in ((self.worker, "/api/disputes/mine/"), (self.arbiter, self.arbiter_url)):
            with self.subTest(url=url):
                self.client.force_authenticate(user=user)
                response = self.client.get(url, {"search": subject}, HTTP_ACCEPT="application/json")
                self.assertEqual(response.status_code, 200)
                rows = response.json()["results"]
                self.assertEqual([row["dispute_id"] for row in rows], [str(opened.data["dispute_id"])])
                self.assertEqual(rows[0]["subject"], subject)
                self.assertEqual(rows[0]["description"], description)

    def test_dispute_search_rejects_null_characters(self):
        for user, url in ((self.worker, "/api/disputes/mine/"), (self.arbiter, self.arbiter_url)):
            with self.subTest(url=url):
                self.client.force_authenticate(user=user)
                response = self.client.get(url, {"search": "file\x00name"})
                self.assertEqual(response.status_code, 400, response.data)

    def test_arbiter_can_review_and_apply_full_release_once(self):
        opened = self._open_dispute()
        dispute_id = opened.data["dispute_id"]
        self.client.force_authenticate(user=self.arbiter)
        queue = self.client.get(f"{self.arbiter_url}?status=OPEN")
        self.assertEqual(queue.status_code, 200, queue.data)
        self.assertEqual(queue.data["summary"]["open"], 1)
        self.assertEqual(self._start_review(dispute_id).status_code, 200)

        decision = self._decide(
            dispute_id, "FULL_RELEASE", "dispute-full-release-001",
        )
        self.assertEqual(decision.status_code, 200, decision.data)
        self.assertEqual(decision.data["held_amount"], self.reservation.amount)
        self.assertEqual(decision.data["release_amount"], self.reservation.amount)
        self.assertEqual(decision.data["refund_amount"], 0)

        self.task.refresh_from_db()
        self.reservation.refresh_from_db()
        self.employer_wallet.refresh_from_db()
        worker_wallet = Wallet.objects.get(user=self.worker)
        self.assertEqual(self.task.status, TaskStatus.COMPLETED)
        self.assertEqual(self.reservation.status, EscrowStatus.RELEASED.value)
        self.assertEqual(self.employer_wallet.reserved_balance, 0)
        self.assertEqual(worker_wallet.available_balance, self.reservation.amount)
        self.assertEqual(
            WalletTransaction.objects.filter(
                transaction_type=WalletTransactionType.ARBITRATION_RELEASE,
            ).count(),
            1,
        )
        self.assertEqual(
            WalletTransaction.objects.filter(
                transaction_type=WalletTransactionType.ARBITRATION_AWARD,
            ).count(),
            1,
        )
        self.assertEqual(EscrowSettlement.objects.filter(
            reservation=self.reservation,
        ).count(), 1)
        self.client.force_authenticate(user=self.arbiter)
        detail = self.client.get(f"{self.arbiter_url}{dispute_id}/")
        self.assertEqual(detail.status_code, 200, detail.data)
        self.assertEqual(len(detail.data["status_history"]), 3)
        self.assertEqual(len(detail.data["settlement"]["ledger_entries"]), 2)

        repeated = self._decide(
            dispute_id, "FULL_RELEASE", "dispute-full-release-001",
        )
        self.assertEqual(repeated.status_code, 200, repeated.data)
        self.assertEqual(repeated.data, decision.data)
        self.assertEqual(WalletTransaction.objects.filter(
            transaction_type=WalletTransactionType.ARBITRATION_AWARD,
        ).count(), 1)
        closed = self.client.post(
            f"{self.arbiter_url}{dispute_id}/close/", {}, format="json",
        )
        self.assertEqual(closed.status_code, 200, closed.data)
        self.assertEqual(closed.data["status"], "CLOSED")
        self.assertIsNotNone(closed.data["closed_at"])

    def test_full_refund_returns_all_remaining_held_funds(self):
        opened = self._open_dispute()
        dispute_id = opened.data["dispute_id"]
        self.assertEqual(self._start_review(dispute_id).status_code, 200)
        response = self._decide(
            dispute_id, "FULL_REFUND", "dispute-full-refund-001",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["release_amount"], 0)
        self.assertEqual(response.data["refund_amount"], self.reservation.amount)
        self.task.refresh_from_db()
        self.employer_wallet.refresh_from_db()
        self.assertEqual(self.task.status, TaskStatus.CANCELLED)
        self.assertEqual(self.employer_wallet.available_balance, 2_000_000)
        self.assertEqual(self.employer_wallet.reserved_balance, 0)
        self.assertEqual(
            WalletTransaction.objects.filter(
                transaction_type=WalletTransactionType.ARBITRATION_REFUND,
            ).count(),
            1,
        )

    def test_partial_settlement_requires_exact_sum_and_records_reason(self):
        opened = self._open_dispute()
        dispute_id = opened.data["dispute_id"]
        self.assertEqual(self._start_review(dispute_id).status_code, 200)
        held = self.reservation.amount

        mismatch = self._decide(
            dispute_id, "PARTIAL_SETTLEMENT", "dispute-partial-bad",
            release_amount=300_000, refund_amount=held - 300_001,
        )
        self.assertEqual(mismatch.status_code, 409, mismatch.data)
        self.assertEqual(WalletTransaction.objects.count(), 1)  # Original escrow hold only.

        key = "dispute-partial-good"
        response = self._decide(
            dispute_id, "PARTIAL_SETTLEMENT", key,
            release_amount=300_000, refund_amount=held - 300_000,
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(
            response.data["release_amount"] + response.data["refund_amount"],
            response.data["held_amount"],
        )
        self.reservation.refresh_from_db()
        self.task.refresh_from_db()
        self.assertEqual(self.reservation.status, EscrowStatus.PARTIALLY_SETTLED.value)
        self.assertEqual(self.task.status, TaskStatus.COMPLETED)
        self.assertEqual(response.data["decision_reason"].startswith("The submitted"), True)

    def test_invalid_dispute_state_transitions_are_rejected(self):
        opened = self._open_dispute()
        self.assertEqual(opened.status_code, 201, opened.data)
        dispute_id = opened.data["dispute_id"]
        self.assertEqual(self._open_dispute().status_code, 409)

        self.client.force_authenticate(user=self.arbiter)
        start_url = f"{self.arbiter_url}{dispute_id}/start-review/"
        self.assertEqual(self.client.post(start_url, {}, format="json").status_code, 200)
        self.assertEqual(self.client.post(start_url, {}, format="json").status_code, 409)
        missing_key = self.client.post(
            f"{self.arbiter_url}{dispute_id}/decision/",
            {
                "decision": "FULL_RELEASE",
                "decision_reason": "The evidence confirms the delivered work was completed.",
            },
            format="json",
        )
        self.assertEqual(missing_key.status_code, 400)
        close_url = f"{self.arbiter_url}{dispute_id}/close/"
        self.assertEqual(self.client.post(close_url, {}, format="json").status_code, 409)

    def test_non_arbiter_cannot_review_or_record_ruling(self):
        opened = self._open_dispute()
        dispute_id = opened.data["dispute_id"]
        self.client.force_authenticate(user=self.employer)
        self.assertEqual(
            self.client.post(
                f"{self.arbiter_url}{dispute_id}/start-review/", {}, format="json",
            ).status_code,
            403,
        )
        self.assertEqual(
            self._decide(dispute_id, "FULL_REFUND", "not-arbiter-key").status_code,
            403,
        )

    def test_invalid_idempotency_key_is_rejected_before_settlement(self):
        dispute_id = self._open_dispute().data["dispute_id"]
        self._start_review(dispute_id)
        response = self._decide(dispute_id, "FULL_REFUND", "case\x00number")
        self.assertEqual(response.status_code, 400, response.data)
        self.assertFalse(EscrowSettlement.objects.exists())

    def test_idempotency_key_cannot_be_reused_with_different_ruling(self):
        opened = self._open_dispute()
        dispute_id = opened.data["dispute_id"]
        self.assertEqual(self._start_review(dispute_id).status_code, 200)
        key = "dispute-reuse-key"
        first = self._decide(
            dispute_id, "PARTIAL_SETTLEMENT", key,
            release_amount=200_000, refund_amount=self.reservation.amount - 200_000,
        )
        self.assertEqual(first.status_code, 200, first.data)
        second = self._decide(
            dispute_id, "PARTIAL_SETTLEMENT", key,
            release_amount=100_000, refund_amount=self.reservation.amount - 100_000,
        )
        self.assertEqual(second.status_code, 409, second.data)
        self.assertEqual(EscrowSettlement.objects.filter(
            reservation=self.reservation,
        ).count(), 1)
