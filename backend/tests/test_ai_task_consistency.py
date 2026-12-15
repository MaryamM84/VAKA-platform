
"""Unit tests for task consistency and graceful AI fallback."""

from unittest import TestCase
from unittest.mock import Mock, patch

from ai.adapters.base import (
    AIAdapter,
    AIAdapterError,
    TaskAnalysisInput,
    TaskAnalysisResult,
)
from ai.adapters.mock import MockAIAdapter
from ai.services.task_consistency import (
    TaskConsistencyService,
    TaskConsistencyStatus,
)


class TaskConsistencyServiceTests(TestCase):

    def setUp(self):
        self.payload = {
            "title": "خرید دسته گل",
            "description": "خرید و تحویل یک دسته گل",
            "estimated_duration_minutes": 60,
        }

    def make_result(self, **overrides):
        values = {
            "title_description_consistent": True,
            "duration_is_reasonable": True,
            "suggested_duration_minutes": 60,
            "reason": "Task is consistent.",
        }

        values.update(overrides)
        return TaskAnalysisResult(**values)

    def test_consistent_task_returns_successful_outcome(self):
        service = TaskConsistencyService(
            adapter=MockAIAdapter()
        )

        result = service.analyze(**self.payload)

        self.assertEqual(
            result.status,
            TaskConsistencyStatus.CONSISTENT,
        )
        self.assertTrue(result.ai_available)
        self.assertFalse(result.needs_review)
        self.assertTrue(result.is_advisory)

    def test_title_description_mismatch_requires_review(self):
        adapter = MockAIAdapter(
            result=self.make_result(
                title_description_consistent=False
            )
        )

        service = TaskConsistencyService(adapter=adapter)

        result = service.analyze(**self.payload)

        self.assertEqual(
            result.status,
            TaskConsistencyStatus.NEEDS_REVIEW,
        )
        self.assertTrue(result.needs_review)
        self.assertTrue(result.ai_available)

    def test_unreasonable_duration_requires_review(self):
        adapter = MockAIAdapter(
            result=self.make_result(
                duration_is_reasonable=False,
                suggested_duration_minutes=120,
            )
        )

        result = TaskConsistencyService(
            adapter=adapter
        ).analyze(**self.payload)

        self.assertTrue(result.needs_review)
        self.assertEqual(
            result.analysis.suggested_duration_minutes,
            120,
        )

    def test_uncertain_ai_result_requires_review(self):
        adapter = MockAIAdapter(
            result=self.make_result(
                title_description_consistent=None,
                duration_is_reasonable=None,
                suggested_duration_minutes=None,
            )
        )

        result = TaskConsistencyService(
            adapter=adapter
        ).analyze(**self.payload)

        self.assertTrue(result.needs_review)
        self.assertIsNone(
            result.analysis.suggested_duration_minutes
        )

    def test_provider_failure_returns_graceful_fallback(self):
        service = TaskConsistencyService(
            adapter=MockAIAdapter(should_fail=True)
        )

        with self.assertLogs(
            "ai.services.task_consistency",
            level="WARNING",
        ):
            result = service.analyze(**self.payload)

        self.assertEqual(
            result.status,
            TaskConsistencyStatus.UNAVAILABLE,
        )
        self.assertFalse(result.ai_available)
        self.assertIsNone(result.analysis)
        self.assertTrue(result.is_advisory)

    @patch(
        "ai.services.task_consistency.get_ai_adapter"
    )
    def test_factory_failure_returns_graceful_fallback(
        self,
        mock_factory,
    ):
        mock_factory.side_effect = AIAdapterError(
            "AI configuration is incomplete."
        )

        with self.assertLogs(
            "ai.services.task_consistency",
            level="WARNING",
        ):
            result = TaskConsistencyService().analyze(
                **self.payload
            )

        self.assertEqual(
            result.status,
            TaskConsistencyStatus.UNAVAILABLE,
        )

    @patch(
        "ai.services.task_consistency.get_ai_adapter"
    )
    def test_service_uses_factory_when_no_adapter_is_injected(
        self,
        mock_factory,
    ):
        mock_factory.return_value = MockAIAdapter()

        result = TaskConsistencyService().analyze(
            **self.payload
        )

        mock_factory.assert_called_once_with()
        self.assertTrue(result.ai_available)

    def test_invalid_duration_does_not_call_ai(self):
        adapter = Mock(spec=AIAdapter)

        service = TaskConsistencyService(adapter=adapter)

        for duration in (
            -1, 0, 301, 1000, True, 60.5, "60", None
        ):
            with self.subTest(duration=duration):
                payload = {
                    **self.payload,
                    "estimated_duration_minutes": duration,
                }

                with self.assertRaises(ValueError):
                    service.analyze(**payload)

        adapter.analyze_task.assert_not_called()

    def test_valid_duration_boundaries_are_accepted(self):
        service = TaskConsistencyService(
            adapter=MockAIAdapter()
        )

        for duration in (1, 300):
            with self.subTest(duration=duration):
                result = service.analyze(
                    **{
                        **self.payload,
                        "estimated_duration_minutes": duration,
                    }
                )

                self.assertTrue(result.ai_available)

    def test_missing_text_does_not_call_ai(self):
        adapter = Mock(spec=AIAdapter)

        service = TaskConsistencyService(adapter=adapter)

        for field in ("title", "description"):
            for value in ("", "   ", None):
                with self.subTest(field=field, value=value):
                    payload = {
                        **self.payload,
                        field: value,
                    }

                    with self.assertRaises(ValueError):
                        service.analyze(**payload)

        adapter.analyze_task.assert_not_called()

    def test_service_passes_correct_input_to_adapter(self):
        adapter = Mock(spec=AIAdapter)
        adapter.analyze_task.return_value = self.make_result()

        service = TaskConsistencyService(adapter=adapter)

        service.analyze(**self.payload)

        adapter.analyze_task.assert_called_once_with(
            TaskAnalysisInput(**self.payload)
        )

    def test_successful_outcome_can_be_serialized(self):
        result = TaskConsistencyService(
            adapter=MockAIAdapter()
        ).analyze(**self.payload)

        data = result.to_dict()

        self.assertEqual(data["status"], "consistent")
        self.assertTrue(data["ai_available"])
        self.assertFalse(data["needs_review"])
        self.assertTrue(data["is_advisory"])
        self.assertTrue(data["title_description_consistent"])
        self.assertTrue(data["duration_is_reasonable"])
        self.assertEqual(
            data["suggested_duration_minutes"],
            60,
        )

    def test_fallback_does_not_fabricate_ai_analysis(self):
        service = TaskConsistencyService(
            adapter=MockAIAdapter(should_fail=True)
        )

        with self.assertLogs(
            "ai.services.task_consistency",
            level="WARNING",
        ):
            data = service.analyze(
                **self.payload
            ).to_dict()

        self.assertFalse(data["ai_available"])
        self.assertEqual(data["status"], "unavailable")
        self.assertIsNone(data["title_description_consistent"])
        self.assertIsNone(data["duration_is_reasonable"])
        self.assertIsNone(data["suggested_duration_minutes"])
        self.assertIsNone(data["reason"])

    def test_ai_suggestion_does_not_modify_original_input(self):
        original = self.payload.copy()

        service = TaskConsistencyService(
            adapter=MockAIAdapter(
                result=self.make_result(
                    duration_is_reasonable=False,
                    suggested_duration_minutes=120,
                )
            )
        )

        result = service.analyze(**self.payload)

        self.assertEqual(self.payload, original)
        self.assertEqual(
            result.analysis.suggested_duration_minutes,
            120,
        )

    def test_provider_error_details_are_not_exposed(self):
        adapter = Mock(spec=AIAdapter)

        adapter.analyze_task.side_effect = AIAdapterError(
            "Sensitive provider details"
        )

        service = TaskConsistencyService(adapter=adapter)

        with self.assertLogs(
            "ai.services.task_consistency",
            level="WARNING",
        ) as logs:
            result = service.analyze(**self.payload)

        self.assertNotIn(
            "Sensitive provider details",
            str(result.to_dict()),
        )

        self.assertNotIn(
            "Sensitive provider details",
            " ".join(logs.output),
        )
