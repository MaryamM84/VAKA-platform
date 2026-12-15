"""Unit tests using explicitly fictional wages, never real market quotes."""

from dataclasses import replace
from unittest import TestCase

from ai.services.historical_pricing import (
    MAX_AMOUNT,
    MAX_SAMPLES,
    PriceDataSource,
    PricingQuery,
    WageSample,
    calculate_price_baseline,
)


class HistoricalPricingTests(TestCase):
    def setUp(self):
        self.query = PricingQuery("demo-category", "تهران", 60)
        self.samples = [
            WageSample("demo-category", "تهران", 60, wage)
            for wage in (100, 200, 300, 400, 500)
        ]

    def calculate(self, samples, query=None, source=PriceDataSource.SYNTHETIC):
        return calculate_price_baseline(query or self.query, samples, source=source)

    def test_empty_history_returns_no_price(self):
        result = self.calculate([], source=PriceDataSource.HISTORICAL)
        self.assertFalse(result.available)
        self.assertEqual(result.sample_count, 0)
        self.assertIsNone(result.suggested_min_amount)
        self.assertIsNone(result.suggested_max_amount)

    def test_insufficient_history_returns_no_price(self):
        result = self.calculate(self.samples[:4])
        self.assertFalse(result.available)
        self.assertEqual(result.sample_count, 4)

    def test_synthetic_source_and_interquartile_range(self):
        result = self.calculate(self.samples)
        self.assertTrue(result.available)
        self.assertEqual(result.source, PriceDataSource.SYNTHETIC)
        self.assertEqual(result.currency_code, "IRR")
        self.assertEqual((result.suggested_min_amount, result.suggested_max_amount), (200, 400))

    def test_historical_source_is_preserved(self):
        result = self.calculate(self.samples, source=PriceDataSource.HISTORICAL)
        self.assertEqual(result.source, PriceDataSource.HISTORICAL)

    def test_normalizes_comparable_wages_to_requested_duration(self):
        result = self.calculate([replace(s, duration_minutes=30) for s in self.samples])
        self.assertEqual((result.suggested_min_amount, result.suggested_max_amount), (400, 800))

    def test_excludes_different_category_city_and_duration(self):
        extras = [replace(self.samples[0], **kwargs) for kwargs in (
            {"category_id": "other"}, {"city": "شیراز"},
            {"duration_minutes": 29}, {"duration_minutes": 121},
        )]
        self.assertEqual(self.calculate(self.samples + extras).sample_count, 5)

    def test_excludes_invalid_and_zero_wages(self):
        extras = [replace(self.samples[0], wage_amount=x) for x in (0, -1, True, MAX_AMOUNT + 1)]
        self.assertEqual(self.calculate(self.samples + extras).sample_count, 5)

    def test_city_normalization(self):
        query = replace(self.query, city="  كرج  ")
        result = self.calculate([replace(s, city="کرج") for s in self.samples], query)
        self.assertTrue(result.available)

    def test_prefers_skill_coverage_and_urgency_under_sample_cap(self):
        query = replace(self.query, skill_ids=frozenset({"skill-a"}), urgency="HIGH")
        weak = [replace(self.samples[0], wage_amount=100)] * MAX_SAMPLES
        strong = [replace(self.samples[0], skill_ids=query.skill_ids, urgency="HIGH", wage_amount=400)] * MAX_SAMPLES
        result = self.calculate(weak + strong, query)
        self.assertEqual(result.sample_count, MAX_SAMPLES)
        self.assertEqual((result.suggested_min_amount, result.suggested_max_amount), (400, 400))

    def test_prefers_closer_duration_under_sample_cap(self):
        near = [replace(self.samples[0], wage_amount=300)] * MAX_SAMPLES
        far = [replace(self.samples[0], duration_minutes=120, wage_amount=100)] * MAX_SAMPLES
        self.assertEqual(self.calculate(far + near).suggested_min_amount, 300)

    def test_extreme_outliers_do_not_define_range(self):
        samples = [replace(self.samples[0], wage_amount=x) for x in (1, 200, 300, 400, 1000000)]
        result = self.calculate(samples)
        self.assertEqual((result.suggested_min_amount, result.suggested_max_amount), (200, 400))

    def test_overflow_returns_no_price(self):
        result = self.calculate([replace(s, duration_minutes=30, wage_amount=MAX_AMOUNT) for s in self.samples])
        self.assertFalse(result.available)

    def test_invalid_query_is_rejected(self):
        for kwargs in ({"duration_minutes": 0}, {"duration_minutes": 301}, {"duration_minutes": True}, {"city": " "}, {"category_id": ""}, {"urgency": "UNKNOWN"}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.calculate(self.samples, replace(self.query, **kwargs))

    def test_source_must_be_explicit_enum(self):
        with self.assertRaises(ValueError):
            self.calculate(self.samples, source="synthetic")
