"""Django/PostGIS integration tests; never call a paid provider."""

import os
from datetime import timedelta
from unittest.mock import Mock, patch
from uuid import uuid4

from django.core.cache import cache
from django.db import DatabaseError, connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.models import ExecutorProfile, Role
from ai.adapters.base import AIAdapter, AIAdapterError
from ai.adapters.price_analysis import PriceAnalysisResult
from ai.adapters.mock import MockAIAdapter
from ai.services.price_suggestion import DEMO_NOTICE
from offers.models import Bid, BidStatus
from payments.lifecycle import EscrowStatus
from payments.models import EscrowReservation, EscrowSettlement, Wallet
from tasks.choices import TaskStatus
from tasks.models import PriceEstimate, Task
from tasks.services import create_task_draft
from tests.test_tasks_api import APITestDataMixin


class AIPriceAPITests(APITestDataMixin, APITestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.employer_role = Role.objects.get_or_create(code="EMPLOYER", defaults={"name": "Employer"})[0]
        self.employer = self.make_employer()
        parent = self.make_category("خرید و تهیه اقلام")
        self.category = self.make_category("خرید گل و هدیه", parent=parent)
        self.client.force_authenticate(user=self.employer)
        self.url = reverse("task-price-suggestion")
        self.payload = {
            "category_id": str(self.category.pk), "title": "خرید گل",
            "description": "خرید و تحویل یک دسته گل", "city": "تهران",
            "estimated_duration_minutes": 60, "urgency": "NORMAL", "skill_ids": [],
        }
        env = patch.dict(os.environ, {"VAKA_PRICE_DATA_SOURCE": "synthetic"})
        env.start()
        self.addCleanup(env.stop)
        factory = patch("ai.services.price_suggestion.get_ai_adapter", return_value=MockAIAdapter())
        self.factory = factory.start()
        self.addCleanup(factory.stop)

    def post_price(self, **changes):
        return self.client.post(self.url, {**self.payload, **changes}, format="json")

    def test_demo_saves_only_estimate_and_does_not_query_financial_history(self):
        with CaptureQueriesContext(connection) as queries:
            response = self.post_price()
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "available")
        self.assertEqual(response.data["data_source"], "synthetic")
        self.assertEqual(response.data["currency_code"], "IRR")
        self.assertEqual(response.data["estimation_method"], "baseline")
        self.assertFalse(response.data["ai_available"])
        self.assertTrue(response.data["is_advisory"])
        self.assertEqual(response.data["historical_sample_count"], 0)
        self.assertIn(DEMO_NOTICE, response.data["reason"])
        self.assertEqual(response.data["persistence_status"], "saved")
        estimate = PriceEstimate.objects.get(pk=response.data["price_estimate_id"])
        self.assertEqual(estimate.requested_by_user, self.employer)
        self.assertEqual(estimate.category, self.category)
        self.assertIsNone(estimate.task_id)
        self.assertEqual(estimate.suggested_min_amount, 2_500_000)
        self.assertEqual(estimate.suggested_max_amount, 3_500_000)
        self.assertEqual(estimate.feature_snapshot["data_source"], "synthetic")
        self.assertNotIn("title", estimate.feature_snapshot)
        self.assertNotIn("description", estimate.feature_snapshot)
        self.assertEqual(Task.objects.count(), 0)
        sql = " ".join(q["sql"].lower() for q in queries.captured_queries)
        for table in ('"escrow_settlements"', '"escrow_reservations"', '"wallets"', '"bids"'):
            self.assertNotIn(table, sql)

    def test_outage_keeps_grounded_range_and_saves_estimate(self):
        self.factory.side_effect = AIAdapterError("private provider details")
        response = self.post_price()
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["estimation_method"], "baseline")
        self.assertFalse(response.data["ai_available"])
        self.assertIsNone(response.data["ai_min_amount"])
        self.assertIsNone(response.data["ai_max_amount"])
        self.assertEqual(response.data["baseline_min_amount"], 2_500_000)
        self.assertEqual(response.data["persistence_status"], "saved")
        self.assertNotIn("private provider details", str(response.data))

    def test_valid_ai_range_is_primary_and_saved_without_blending(self):
        adapter = Mock(spec=AIAdapter)
        adapter.model = "gpt-5.4-mini"
        adapter.analyze_price.return_value = PriceAnalysisResult(3_200_000, 4_500_000, 3, "توضیح")
        self.factory.return_value = adapter
        response = self.post_price()
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["estimation_method"], "ai")
        self.assertTrue(response.data["ai_available"])
        self.assertEqual(response.data["ai_min_amount"], 3_200_000)
        self.assertEqual(response.data["ai_max_amount"], 4_500_000)
        self.assertEqual(response.data["baseline_max_amount"], 3_500_000)
        self.assertNotIn("suggested_min_amount", response.data)
        self.assertNotIn("suggested_max_amount", response.data)
        estimate = PriceEstimate.objects.get(pk=response.data["price_estimate_id"])
        self.assertEqual(estimate.suggested_min_amount, 3_200_000)
        self.assertEqual(estimate.suggested_max_amount, 4_500_000)
        self.assertEqual(estimate.feature_snapshot["ai_max_amount"], 4_500_000)

    def test_disabled_and_unknown_mode_skip_ai_and_storage(self):
        for mode in ("disabled", "unknown"):
            with self.subTest(mode=mode), patch.dict(os.environ, {"VAKA_PRICE_DATA_SOURCE": mode}):
                response = self.post_price()
                self.assertEqual(response.status_code, 200, response.data)
                self.assertEqual(response.data["status"], "disabled")
                self.assertIsNone(response.data["price_estimate_id"])
        self.factory.assert_not_called()
        self.assertEqual(PriceEstimate.objects.count(), 0)

    def test_insufficient_demo_samples_skip_ai_and_storage(self):
        response = self.post_price(city="شیراز")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "insufficient_data")
        self.assertIsNone(response.data["ai_min_amount"])
        self.assertIsNone(response.data["baseline_min_amount"])
        self.factory.assert_not_called()
        self.assertEqual(PriceEstimate.objects.count(), 0)

    def test_historical_mode_empty_does_not_fall_back_to_demo(self):
        with patch.dict(os.environ, {"VAKA_PRICE_DATA_SOURCE": "historical"}):
            response = self.post_price()
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "insufficient_data")
        self.assertEqual(response.data["data_source"], "historical")
        self.assertEqual(response.data["sample_count"], 0)
        self.factory.assert_not_called()
        self.assertEqual(PriceEstimate.objects.count(), 0)

    def test_history_read_failure_is_advisory(self):
        with patch.dict(os.environ, {"VAKA_PRICE_DATA_SOURCE": "historical"}), patch(
            "ai.services.django_price_history.load_historical_wages", side_effect=DatabaseError("private SQL")
        ):
            response = self.post_price()
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "unavailable")
        self.assertNotIn("private SQL", str(response.data))
        self.factory.assert_not_called()

    def test_estimate_save_failure_preserves_advisory_result(self):
        with patch("tasks.ai_pricing.PriceEstimate.objects.create", side_effect=DatabaseError("private SQL")):
            response = self.post_price()
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "available")
        self.assertEqual(response.data["persistence_status"], "unavailable")
        self.assertIsNone(response.data["price_estimate_id"])
        self.assertNotIn("private SQL", str(response.data))

    def test_invalid_payload_and_source_override_rejected_before_ai(self):
        for changes in ({"estimated_duration_minutes": 0}, {"estimated_duration_minutes": 301},
                        {"estimated_duration_minutes": True}, {"category_id": "bad"},
                        {"category_id": str(uuid4())}, {"description": " "}, {"city": 123},
                        {"data_source": "historical"}, {"wage_budget_amount": 1},
                        {"skill_ids": [str(uuid4())]}):
            with self.subTest(changes=changes):
                response = self.post_price(**changes)
                self.assertEqual(response.status_code, 400, response.data)
        self.factory.assert_not_called()
        self.assertEqual(PriceEstimate.objects.count(), 0)

    def test_skill_validation_and_duplicate_rejection(self):
        skill = self.make_skill("خرید", category=self.category)
        other = self.make_skill("دیگر", category=self.make_category())
        for ids in ([str(other.pk)], [str(skill.pk), str(skill.pk)]):
            response = self.post_price(skill_ids=ids)
            self.assertEqual(response.status_code, 400, response.data)
        response = self.post_price(skill_ids=[str(skill.pk)])
        self.assertEqual(response.status_code, 200, response.data)
        estimate = PriceEstimate.objects.get(pk=response.data["price_estimate_id"])
        self.assertEqual(estimate.feature_snapshot["skill_ids"], [str(skill.pk)])

    def test_permissions(self):
        self.client.force_authenticate(user=None)
        self.assertEqual(self.post_price().status_code, 401)
        self.client.force_authenticate(user=self.make_user("09120000002"))
        self.assertEqual(self.post_price().status_code, 403)
        self.factory.assert_not_called()

    @patch("tasks.ai_pricing.PriceSuggestionThrottle.rate", "2/min")
    def test_rate_limit(self):
        for _ in range(2):
            self.assertEqual(self.post_price().status_code, 200)
        self.assertEqual(self.post_price().status_code, 429)
        self.assertEqual(self.factory.call_count, 2)

    def make_settled_fixture(self, employer, worker, wage, *, city="تهران", task_status=TaskStatus.COMPLETED):
        """Test-only financial rows; never use this factory on the live DB."""
        now = timezone.now()
        task = create_task_draft(employer=employer, data={
            "category": self.category, "title": "خرید گل", "description": "خرید گل",
            "estimated_duration_minutes": 60, "wage_budget_amount": wage + 100_000,
            "execution_window_start_at": now - timedelta(hours=2),
            "execution_window_end_at": now - timedelta(hours=1),
            "proposal_deadline_at": now - timedelta(hours=3), "delivery_criteria": "تحویل",
            "locations": [{"location_type": "PICKUP", "stop_order": 1, "city": city,
                           "region": "مرکز", "latitude": 35.7, "longitude": 51.4}],
        })
        Task.objects.filter(pk=task.pk).update(status=task_status)
        bid = Bid.objects.create(task=task, executor_profile=worker, proposed_wage_amount=wage,
                                 proposed_duration_minutes=60, message="test", status=BidStatus.ACCEPTED)
        wallet, _ = Wallet.objects.get_or_create(user=employer)
        reservation = EscrowReservation.objects.create(
            task=task, bid=bid, wallet=wallet, labor_amount=wage, expense_amount=0,
            amount=wage, platform_fee_amount=0, platform_fee_rate_bps=0,
            status=EscrowStatus.RELEASED.value, settled_at=now,
            idempotency_key=str(uuid4()),
        )
        EscrowSettlement.objects.create(
            reservation=reservation, task=task, strategy=EscrowSettlement.Strategy.EMPLOYER_APPROVAL,
            held_amount=wage, released_amount=wage, refunded_amount=0,
            worker_credit_amount=wage, platform_fee_amount=0,
            idempotency_key=str(uuid4()), reason="test fixture",
        )

    def test_historical_uses_only_own_completed_comparable_settlements(self):
        worker = ExecutorProfile.objects.create(user=self.make_user("09120000003"))
        other = self.make_employer("09120000004")
        for wage in (100_000, 200_000, 300_000, 400_000, 500_000):
            self.make_settled_fixture(self.employer, worker, wage)
        self.make_settled_fixture(other, worker, 9_000_000)
        self.make_settled_fixture(self.employer, worker, 8_000_000, city="کرج")
        self.make_settled_fixture(self.employer, worker, 7_000_000, task_status=TaskStatus.CANCELLED)
        with patch.dict(os.environ, {"VAKA_PRICE_DATA_SOURCE": "historical"}):
            response = self.post_price()
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["data_source"], "historical")
        self.assertEqual(response.data["historical_sample_count"], 5)
        self.assertEqual(response.data["baseline_min_amount"], 200_000)
        self.assertEqual(response.data["baseline_max_amount"], 400_000)
        self.assertIsNone(response.data["dataset_version"])
