"""Demo fixtures and explicit data-source selection, without database writes."""

from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock, patch

from ai.services.historical_pricing import PriceDataSource, PricingQuery, WageSample
from ai.services.synthetic_pricing import (
    PriceSourceMode, get_price_source_mode, get_synthetic_wage_samples,
    select_price_baseline,
)


class SyntheticPricingTests(TestCase):
    def setUp(self):
        self.query = PricingQuery("local-category-id", "تهران", 60)
        self.catalog = {
            "category_name": "خرید گل و هدیه",
            "parent_category_name": "خرید و تهیه اقلام",
        }

    def select(self, samples=(), *, query=None, mode=PriceSourceMode.SYNTHETIC,
               catalog=None, loader=None):
        return select_price_baseline(
            query or self.query,
            **(catalog or self.catalog), mode=mode,
            historical_loader=loader if loader is not None else lambda _: samples,
        )

    def test_empty_history_is_unavailable_in_historical_mode(self):
        result = self.select(mode=PriceSourceMode.HISTORICAL)
        self.assertFalse(result.available)
        self.assertEqual(result.source, PriceDataSource.HISTORICAL)
        self.assertEqual(result.sample_count, 0)

    def test_explicit_demo_opt_in_returns_labeled_estimate(self):
        result = self.select()
        self.assertTrue(result.available)
        self.assertEqual(result.source, PriceDataSource.SYNTHETIC)
        self.assertEqual((result.suggested_min_amount, result.suggested_max_amount), (2_500_000, 3_500_000))

    def test_synthetic_never_reads_real_history(self):
        loader = Mock(side_effect=AssertionError("Historical loader must not run"))
        result = self.select(loader=loader)
        self.assertEqual(result.source, PriceDataSource.SYNTHETIC)
        loader.assert_not_called()

    def test_historical_calls_loader_and_uses_real_history_only(self):
        samples = [WageSample(self.query.category_id, self.query.city, 60, 900_000) for _ in range(5)]
        loader = Mock(return_value=samples)
        with patch("ai.services.synthetic_pricing.get_synthetic_wage_samples") as demo:
            result = self.select(mode=PriceSourceMode.HISTORICAL, loader=loader)
        loader.assert_called_once_with(self.query)
        demo.assert_not_called()
        self.assertEqual(result.source, PriceDataSource.HISTORICAL)
        self.assertEqual(result.suggested_min_amount, 900_000)
        self.assertEqual(result.sample_count, 5)

    def test_insufficient_real_history_never_falls_back_to_demo(self):
        samples = [WageSample(self.query.category_id, self.query.city, 60, 1) for _ in range(4)]
        result = self.select(samples, mode=PriceSourceMode.HISTORICAL)
        self.assertEqual(result.source, PriceDataSource.HISTORICAL)
        self.assertFalse(result.available)
        self.assertEqual(result.sample_count, 4)

    def test_unsupported_city_does_not_invent_samples(self):
        result = self.select(query=replace(self.query, city="شیراز"))
        self.assertFalse(result.available)

    def test_unknown_category_does_not_invent_samples(self):
        result = self.select(catalog={**self.catalog, "category_name": "unknown"})
        self.assertFalse(result.available)

    def test_wrong_parent_does_not_match(self):
        result = self.select(catalog={**self.catalog, "parent_category_name": "unknown"})
        self.assertFalse(result.available)

    def test_duration_outside_demo_coverage_is_unavailable(self):
        result = self.select(query=replace(self.query, duration_minutes=1))
        self.assertFalse(result.available)

    def test_invalid_mode_override_is_rejected(self):
        with self.assertRaises(ValueError):
            self.select(mode="historical")

    def test_disabled_never_calls_either_loader(self):
        loader = Mock()
        with patch("ai.services.synthetic_pricing.get_synthetic_wage_samples") as demo:
            result = self.select(mode=PriceSourceMode.DISABLED, loader=loader)
        self.assertIsNone(result)
        loader.assert_not_called()
        demo.assert_not_called()

    def test_unset_mode_is_disabled(self):
        with patch.dict("os.environ", {}, clear=True):
            self.assertEqual(get_price_source_mode(), PriceSourceMode.DISABLED)

    def test_invalid_environment_value_fails_closed(self):
        with patch.dict("os.environ", {"VAKA_PRICE_DATA_SOURCE": "true"}):
            self.assertEqual(get_price_source_mode(), PriceSourceMode.DISABLED)

    def test_environment_mode_controls_selection(self):
        loader = Mock()
        with patch.dict("os.environ", {"VAKA_PRICE_DATA_SOURCE": " Synthetic "}):
            result = self.select(mode=None, loader=loader)
        self.assertEqual(result.source, PriceDataSource.SYNTHETIC)
        loader.assert_not_called()

    def test_environment_can_explicitly_enable_historical_loader(self):
        loader = Mock(return_value=())
        with patch.dict("os.environ", {"VAKA_PRICE_DATA_SOURCE": "historical"}):
            result = self.select(mode=None, loader=loader)
        loader.assert_called_once_with(self.query)
        self.assertEqual(result.source, PriceDataSource.HISTORICAL)

    def test_historical_without_implemented_loader_is_unavailable(self):
        result = select_price_baseline(self.query, **self.catalog, mode=PriceSourceMode.HISTORICAL)
        self.assertFalse(result.available)
        self.assertEqual(result.source, PriceDataSource.HISTORICAL)

    def test_fixture_is_reproducible_and_uses_local_category_id(self):
        first = get_synthetic_wage_samples(category_id=self.query.category_id, **self.catalog)
        second = get_synthetic_wage_samples(category_id=self.query.category_id, **self.catalog)
        self.assertEqual(first, second)
        self.assertEqual(len(first), 50)
        self.assertTrue(all(s.category_id == self.query.category_id for s in first))

    def test_json_fixture_is_read_from_disk(self):
        from ai.services.synthetic_pricing import DEMO_DATASET_PATH, _load_demo_rows
        self.assertTrue(DEMO_DATASET_PATH.is_file())
        self.assertEqual(len(_load_demo_rows()), 300)

    def test_catalog_normalization_handles_arabic_letters(self):
        result = self.select(catalog={**self.catalog, "parent_category_name": "خريد و تهيه اقلام"})
        self.assertTrue(result.available)
