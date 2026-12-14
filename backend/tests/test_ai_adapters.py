
"""Unit tests for the AI adapter contract and mock provider."""

from unittest import TestCase

from ai.adapters.base import (
    AIAdapter,
    AIAdapterError,
    TaskAnalysisInput,
    TaskAnalysisResult,
)
from ai.adapters.mock import MockAIAdapter


class AIAdapterContractTests(TestCase):

    def test_abstract_adapter_cannot_be_instantiated(self):
        with self.assertRaises(TypeError):
            AIAdapter()

    def test_mock_implements_adapter_interface(self):
        self.assertIsInstance(MockAIAdapter(), AIAdapter)


class TaskAnalysisResultTests(TestCase):

    def test_consistent_task_does_not_need_review(self):
        result = TaskAnalysisResult(
            title_description_consistent=True,
            duration_is_reasonable=True,
            suggested_duration_minutes=60,
            reason="Consistent task.",
        )

        self.assertFalse(result.needs_review)

    def test_title_description_mismatch_needs_review(self):
        result = TaskAnalysisResult(
            title_description_consistent=False,
            duration_is_reasonable=True,
            suggested_duration_minutes=60,
            reason="Title and description do not match.",
        )

        self.assertTrue(result.needs_review)

    def test_unreasonable_duration_needs_review(self):
        result = TaskAnalysisResult(
            title_description_consistent=True,
            duration_is_reasonable=False,
            suggested_duration_minutes=120,
            reason="Estimated duration is unreasonable.",
        )

        self.assertTrue(result.needs_review)

    def test_unknown_consistency_values_need_review(self):
        cases = [
            (None, True),
            (True, None),
            (None, None),
        ]

        for consistent, reasonable in cases:
            with self.subTest(
                consistent=consistent,
                reasonable=reasonable,
            ):
                result = TaskAnalysisResult(
                    title_description_consistent=consistent,
                    duration_is_reasonable=reasonable,
                    suggested_duration_minutes=None,
                    reason="Insufficient information.",
                )

                self.assertTrue(result.needs_review)


class MockAIAdapterTests(TestCase):

    def setUp(self):
        self.task = TaskAnalysisInput(
            title="خرید دسته گل",
            description="خرید و تحویل یک دسته گل",
            estimated_duration_minutes=60,
        )

    def test_mock_returns_standard_analysis_result(self):
        result = MockAIAdapter().analyze_task(self.task)

        self.assertIsInstance(result, TaskAnalysisResult)

    def test_default_mock_returns_consistent_result(self):
        result = MockAIAdapter().analyze_task(self.task)

        self.assertTrue(result.title_description_consistent)
        self.assertTrue(result.duration_is_reasonable)
        self.assertEqual(result.suggested_duration_minutes, 60)
        self.assertFalse(result.needs_review)

    def test_mock_supports_custom_analysis_result(self):
        expected = TaskAnalysisResult(
            title_description_consistent=False,
            duration_is_reasonable=True,
            suggested_duration_minutes=60,
            reason="Simulated mismatch.",
        )

        adapter = MockAIAdapter(result=expected)

        result = adapter.analyze_task(self.task)

        self.assertEqual(result, expected)
        self.assertTrue(result.needs_review)

    def test_mock_simulates_provider_failure(self):
        adapter = MockAIAdapter(should_fail=True)

        with self.assertRaises(AIAdapterError):
            adapter.analyze_task(self.task)

    def test_mock_returns_deterministic_results(self):
        adapter = MockAIAdapter()

        first = adapter.analyze_task(self.task)
        second = adapter.analyze_task(self.task)

        self.assertEqual(first, second)
