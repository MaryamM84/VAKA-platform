"""Price adapter contract tests without live API calls."""

import json
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock

from ai.adapters.base import AIAdapterError, TaskAnalysisInput
from ai.adapters.mock import MockAIAdapter
from ai.adapters.price_analysis import (
    ComparablePriceSample, PriceAnalysisInput, PriceAnalysisResult, request_price_analysis,
    validate_price_analysis,
)


class PriceAnalysisTests(TestCase):
    def setUp(self):
        self.task = PriceAnalysisInput(
            title="خرید گل", description="خرید و تحویل دسته گل",
            category_name="خرید گل و هدیه", city="تهران",
            estimated_duration_minutes=60, urgency="NORMAL", skill_names=(),
            data_source="synthetic", samples=tuple(ComparablePriceSample(w, 60) for w in (2_000_000, 2_500_000, 3_000_000, 3_500_000, 4_000_000)),
        )
        self.data = dict(ai_min_amount=2_600_000,
                         ai_max_amount=3_400_000,
                         difficulty_level=2, reason="نمونه مصنوعی دمو")
        self.client = Mock()
        self.client.responses.create.return_value.status = "completed"
        self.client.responses.create.return_value.output_text = json.dumps(self.data)

    def test_valid_price_response(self):
        self.assertEqual(validate_price_analysis(self.data, self.task), PriceAnalysisResult(**self.data))

    def test_rejects_invalid_or_implausible_amounts(self):
        for changes in ({"ai_min_amount": 1}, {"ai_max_amount": 9_000_000}, {"ai_min_amount": 3_500_000}, {"ai_min_amount": True}, {"ai_max_amount": 3_000_000.0}):
            with self.subTest(changes=changes), self.assertRaises(AIAdapterError):
                validate_price_analysis({**self.data, **changes}, self.task)

    def test_independent_ai_range_can_exceed_iqr(self):
        result = validate_price_analysis({**self.data, "ai_min_amount": 3_200_000,
                                          "ai_max_amount": 4_500_000}, self.task)
        self.assertEqual(result.ai_max_amount, 4_500_000)

    def test_null_or_partial_range_is_unavailable(self):
        for lower, upper in ((None, None), (None, 3_000_000), (2_000_000, None)):
            with self.subTest(lower=lower, upper=upper), self.assertRaises(AIAdapterError):
                validate_price_analysis({**self.data, "ai_min_amount": lower, "ai_max_amount": upper}, self.task)

    def test_invalid_difficulty(self):
        for value in (0, 6, True, "2"):
            with self.subTest(value=value), self.assertRaises(AIAdapterError):
                validate_price_analysis({**self.data, "difficulty_level": value}, self.task)

    def test_uncertain_difficulty(self):
        self.assertIsNone(validate_price_analysis({**self.data, "difficulty_level": None}, self.task).difficulty_level)

    def test_rejects_invalid_explanation(self):
        for value in (None, "  ", "x" * 1001):
            with self.subTest(value=value), self.assertRaises(AIAdapterError):
                validate_price_analysis({**self.data, "reason": value}, self.task)

    def test_rejects_invalid_shape(self):
        for value in ([], {"reason": "x"}, {**self.data, "currency": "USD"}):
            with self.subTest(value=value), self.assertRaises(AIAdapterError):
                validate_price_analysis(value, self.task)

    def test_invalid_grounding_rejected(self):
        for changes in ({"samples": ()}, {"currency_code": "USD"}, {"data_source": "unknown"}, {"samples": (None,) * 5}, {"estimated_duration_minutes": 301}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replace(self.task, **changes)

    def test_request_uses_structured_output_and_grounded_data(self):
        result = request_price_analysis(self.client, "test-model", self.task)
        self.assertEqual(result, PriceAnalysisResult(**self.data))
        kwargs = self.client.responses.create.call_args.kwargs
        self.assertFalse(kwargs["store"])
        self.assertTrue(kwargs["text"]["format"]["strict"])
        self.assertEqual(json.loads(kwargs["input"])["data_source"], "synthetic")
        payload = json.loads(kwargs["input"])
        self.assertEqual(payload["currency_code"], "IRR")
        self.assertNotIn("baseline_min_amount", payload)
        self.assertNotIn("baseline_max_amount", payload)
        self.assertEqual(len(payload["samples"]), 5)
        self.assertEqual(payload["samples"][0]["wage_amount"], 2_000_000)

    def test_incomplete_response(self):
        self.client.responses.create.return_value.status = "incomplete"
        with self.assertRaises(AIAdapterError):
            request_price_analysis(self.client, "test-model", self.task)

    def test_invalid_json(self):
        self.client.responses.create.return_value.output_text = "not json"
        with self.assertRaises(AIAdapterError):
            request_price_analysis(self.client, "test-model", self.task)

    def test_empty_output(self):
        self.client.responses.create.return_value.output_text = ""
        with self.assertRaises(AIAdapterError):
            request_price_analysis(self.client, "test-model", self.task)

    def test_mock_price_is_deterministic(self):
        adapter = MockAIAdapter()
        first = adapter.analyze_price(self.task)
        self.assertEqual(first, adapter.analyze_price(self.task))
        self.assertIsNone(first.ai_min_amount)
        self.assertIsNone(first.ai_max_amount)

    def test_mock_failure(self):
        with self.assertRaises(AIAdapterError):
            MockAIAdapter(should_fail=True).analyze_price(self.task)

    def test_mock_consistency_unchanged(self):
        result = MockAIAdapter().analyze_task(TaskAnalysisInput("title", "desc", 60))
        self.assertFalse(result.needs_review)
        self.assertEqual(result.suggested_duration_minutes, 60)
