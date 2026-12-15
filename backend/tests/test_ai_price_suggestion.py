"""Pure orchestration tests: no database, SDK, or paid API calls."""

import os
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock, patch

from ai.adapters.base import AIAdapter, AIAdapterError
from ai.adapters.mock import MockAIAdapter
from ai.adapters.price_analysis import PriceAnalysisResult
from ai.services.historical_pricing import PricingQuery, WageSample
from ai.services.price_suggestion import (
    BASELINE_VERSION, DEMO_NOTICE, PriceSuggestionService, PriceSuggestionStatus,
)
from ai.services.synthetic_pricing import DEMO_DATASET_VERSION, PriceSourceMode


class PriceSuggestionTests(TestCase):
    def setUp(self):
        self.query = PricingQuery("flowers", "تهران", 60)
        self.payload = dict(
            query=self.query, title="خرید گل", description="خرید و تحویل گل",
            category_name="خرید گل و هدیه", parent_category_name="خرید و تهیه اقلام",
        )
        self.adapter = Mock(spec=AIAdapter)
        self.adapter.model = "gpt-5.4-mini"
        self.adapter.analyze_price.side_effect = lambda task: PriceAnalysisResult(
            2_600_000, 3_800_000, 2, "توضیح نمونه",
        )
        self.loader = Mock(side_effect=AssertionError("Historical data must not be read"))

    def suggest(self, mode=PriceSourceMode.SYNTHETIC, **changes):
        return PriceSuggestionService(
            self.adapter, mode=mode, historical_loader=self.loader,
        ).suggest(**{**self.payload, **changes})

    def test_synthetic_success_is_labeled_and_grounded(self):
        result = self.suggest()
        self.assertEqual(result.status, PriceSuggestionStatus.AVAILABLE)
        self.assertEqual(result.data_source, "synthetic")
        self.assertEqual(result.dataset_version, DEMO_DATASET_VERSION)
        self.assertGreaterEqual(result.sample_count, 5)
        self.assertEqual(result.historical_sample_count, 0)
        self.assertTrue(result.ai_available)
        self.assertTrue(result.is_advisory)
        self.assertEqual(result.currency_code, "IRR")
        self.assertEqual(result.estimation_method, "ai")
        self.assertEqual(result.model_version, "gpt-5.4-mini")
        self.assertIn(DEMO_NOTICE, result.reason)
        self.assertEqual(result.difficulty_level, 2)
        self.assertEqual(result.ai_min_amount, 2_600_000)
        self.assertEqual(result.selected_max_amount, 3_800_000)
        self.loader.assert_not_called()

    def test_sends_grounded_context_only(self):
        self.suggest(skill_names=("خرید",))
        task = self.adapter.analyze_price.call_args.args[0]
        self.assertEqual(task.skill_names, ("خرید",))
        self.assertEqual(task.title, self.payload["title"])
        self.assertEqual(task.city, self.query.city)
        self.assertEqual(task.data_source, "synthetic")
        self.assertFalse(hasattr(task, "baseline_min_amount"))
        self.assertFalse(hasattr(task, "baseline_max_amount"))
        self.assertEqual(len(task.samples), 15)
        self.loader.assert_not_called()

    def test_valid_ai_outside_baseline_is_selected_without_blending(self):
        self.adapter.analyze_price.side_effect = None
        self.adapter.analyze_price.return_value = PriceAnalysisResult(
            3_200_000, 4_500_000, 3, "توضیح",
        )
        result = self.suggest()
        self.assertEqual(result.selected_min_amount, 3_200_000)
        self.assertEqual(result.selected_max_amount, 4_500_000)
        self.assertEqual(result.baseline_max_amount, 3_500_000)
        self.assertNotIn("suggested_min_amount", result.to_dict())
        self.assertNotIn("suggested_max_amount", result.to_dict())

    def test_provider_failure_keeps_baseline_without_leaking_details(self):
        self.adapter.analyze_price.side_effect = AIAdapterError("secret-token")
        with self.assertLogs("ai.services.price_suggestion", level="WARNING") as logs:
            result = self.suggest()
        self.assertEqual(result.status, PriceSuggestionStatus.AVAILABLE)
        self.assertFalse(result.ai_available)
        self.assertEqual(result.estimation_method, "baseline")
        self.assertEqual(result.model_version, BASELINE_VERSION)
        self.assertEqual(result.selected_min_amount, result.baseline_min_amount)
        self.assertEqual(result.selected_max_amount, result.baseline_max_amount)
        self.assertIsNone(result.ai_min_amount)
        self.assertIsNone(result.ai_max_amount)
        self.assertIsNone(result.difficulty_level)
        self.assertNotIn("secret-token", str(result.to_dict()) + str(logs.output))
        self.assertIn(DEMO_NOTICE, result.reason)

    def test_factory_failure_falls_back(self):
        with patch("ai.services.price_suggestion.get_ai_adapter", side_effect=AIAdapterError("disabled")) as factory:
            result = PriceSuggestionService(mode=PriceSourceMode.SYNTHETIC).suggest(**self.payload)
        factory.assert_called_once_with()
        self.assertEqual(result.estimation_method, "baseline")

    def test_factory_is_used_when_no_adapter_injected(self):
        with patch("ai.services.price_suggestion.get_ai_adapter", return_value=self.adapter) as factory:
            result = PriceSuggestionService(mode=PriceSourceMode.SYNTHETIC).suggest(**self.payload)
        factory.assert_called_once_with()
        self.assertTrue(result.ai_available)

    def test_invalid_adapter_results_fall_back(self):
        for invalid in (
            PriceAnalysisResult(1, 2, 2, "invalid range"),
            PriceAnalysisResult(1, 2, True, "invalid difficulty"),
            PriceAnalysisResult(None, None, None, "uncertain"),
            PriceAnalysisResult(None, 3_000_000, 2, "partial"),
            None, {"reason": "not a result"},
        ):
            with self.subTest(invalid=invalid):
                self.adapter.analyze_price.side_effect = None
                self.adapter.analyze_price.return_value = invalid
                result = self.suggest()
                self.assertEqual(result.estimation_method, "baseline")
                self.assertFalse(result.ai_available)

    def test_mock_is_explicit_and_not_reported_as_live_ai(self):
        result = PriceSuggestionService(MockAIAdapter(), mode=PriceSourceMode.SYNTHETIC).suggest(**self.payload)
        self.assertEqual(result.estimation_method, "baseline")
        self.assertEqual(result.model_version, BASELINE_VERSION)
        self.assertFalse(result.ai_available)
        self.assertIn(DEMO_NOTICE, result.reason)

    def test_unsupported_category_or_city_skips_ai_and_history(self):
        for changes in ({"category_name": "unknown"}, {"query": replace(self.query, city="شیراز")}):
            with self.subTest(changes=changes):
                result = self.suggest(**changes)
                self.assertEqual(result.status, PriceSuggestionStatus.INSUFFICIENT_DATA)
                self.assertIsNone(result.selected_min_amount)
                self.assertIsNone(result.estimation_method)
        self.adapter.analyze_price.assert_not_called()
        self.loader.assert_not_called()

    def test_disabled_skips_both_sources_and_ai(self):
        result = self.suggest(PriceSourceMode.DISABLED)
        self.assertEqual(result.status, PriceSuggestionStatus.DISABLED)
        self.assertIsNone(result.data_source)
        self.assertIsNone(result.selected_max_amount)
        self.loader.assert_not_called()
        self.adapter.analyze_price.assert_not_called()

    def test_historical_without_loader_is_unavailable(self):
        result = PriceSuggestionService(self.adapter, mode=PriceSourceMode.HISTORICAL).suggest(**self.payload)
        self.assertEqual(result.status, PriceSuggestionStatus.UNAVAILABLE)
        self.assertEqual(result.data_source, "historical")
        self.assertIsNone(result.selected_min_amount)
        self.adapter.analyze_price.assert_not_called()

    def test_historical_loader_only_called_when_explicitly_enabled(self):
        self.loader.side_effect = None
        self.loader.return_value = [WageSample("flowers", "تهران", 60, amount) for amount in (100, 200, 300, 400, 500)]
        self.adapter.analyze_price.side_effect = None
        self.adapter.analyze_price.return_value = PriceAnalysisResult(250, 450, 3, "grounded")
        result = self.suggest(PriceSourceMode.HISTORICAL)
        self.loader.assert_called_once_with(self.query)
        self.assertEqual(result.data_source, "historical")
        self.assertEqual(result.historical_sample_count, 5)
        self.assertEqual(result.sample_count, 5)
        self.assertIsNone(result.dataset_version)
        self.assertEqual((result.baseline_min_amount, result.baseline_max_amount), (200, 400))
        self.assertEqual((result.selected_min_amount, result.selected_max_amount), (250, 450))
        self.assertNotIn(DEMO_NOTICE, result.reason)

    def test_missing_json_fails_safely_without_history_or_ai(self):
        from pathlib import Path
        with patch("ai.services.synthetic_pricing.DEMO_DATASET_PATH", Path("missing-price-samples.json")):
            result = self.suggest()
        self.assertEqual(result.status, PriceSuggestionStatus.UNAVAILABLE)
        self.assertIsNone(result.selected_min_amount)
        self.loader.assert_not_called()
        self.adapter.analyze_price.assert_not_called()

    def test_empty_historical_does_not_switch_to_demo(self):
        self.loader.side_effect = None
        self.loader.return_value = []
        result = self.suggest(PriceSourceMode.HISTORICAL)
        self.assertEqual(result.status, PriceSuggestionStatus.INSUFFICIENT_DATA)
        self.assertEqual(result.data_source, "historical")
        self.assertIsNone(result.selected_min_amount)
        self.adapter.analyze_price.assert_not_called()

    def test_environment_selects_mode_at_call_time(self):
        service = PriceSuggestionService(self.adapter, historical_loader=self.loader)
        for value, expected in (("synthetic", "available"), ("disabled", "disabled"), ("invalid", "disabled")):
            with self.subTest(value=value), patch.dict(os.environ, {"VAKA_PRICE_DATA_SOURCE": value}):
                self.assertEqual(service.suggest(**self.payload).status.value, expected)
        self.loader.assert_not_called()

    def test_default_environment_fails_closed_without_factory(self):
        with patch.dict(os.environ, {}, clear=True), patch("ai.services.price_suggestion.get_ai_adapter") as factory:
            result = PriceSuggestionService().suggest(**self.payload)
        self.assertEqual(result.status, PriceSuggestionStatus.DISABLED)
        factory.assert_not_called()

    def test_invalid_text_rejected_before_ai_or_history(self):
        for changes in ({"title": " "}, {"description": "x" * 4001}, {"skill_names": ("",)}, {"category_name": ""}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.suggest(**changes)
        self.adapter.analyze_price.assert_not_called()
        self.loader.assert_not_called()

    def test_to_dict_is_serializable_and_preserves_provenance(self):
        import json
        data = json.loads(json.dumps(self.suggest().to_dict()))
        self.assertEqual(data["status"], "available")
        self.assertEqual(data["data_source"], "synthetic")
        self.assertTrue(data["is_advisory"])
        self.assertEqual(data["historical_sample_count"], 0)
