
"""Unit tests for the AvalAI adapter and response validation."""

import json
from unittest import TestCase
from unittest.mock import Mock, patch

from openai import OpenAIError, APITimeoutError

from ai.adapters.base import (
    AIAdapter,
    AIAdapterError,
    TaskAnalysisInput,
    TaskAnalysisResult,
)
from ai.adapters.avalai import AvalAIAdapter


class AvalAIAdapterTests(TestCase):

    def setUp(self):
        patcher = patch("ai.adapters.avalai.OpenAI")
        self.mock_openai = patcher.start()
        self.addCleanup(patcher.stop)

        self.adapter = AvalAIAdapter(
            api_key="test-key-not-real",
            base_url="https://example.com/v1",
            model="test-model",
            timeout=8.0,
        )

        self.client = self.mock_openai.return_value
        self.create_response = self.client.responses.create

        self.task = TaskAnalysisInput(
            title="خرید دسته گل",
            description="خرید و تحویل یک دسته گل",
            estimated_duration_minutes=60,
        )

    def valid_payload(self, **overrides):
        payload = {
            "title_description_consistent": True,
            "duration_is_reasonable": True,
            "suggested_duration_minutes": 60,
            "reason": "عنوان و توضیحات همخوانی دارند.",
        }

        payload.update(overrides)
        return payload

    def mock_response(self, payload):
        self.create_response.return_value = Mock(
            status="completed",
            output_text=json.dumps(
                payload,
                ensure_ascii=False,
            ),
        )

    def test_adapter_implements_common_interface(self):
        self.assertIsInstance(self.adapter, AIAdapter)

    def test_client_uses_expected_configuration(self):
        self.mock_openai.assert_called_once_with(
            api_key="test-key-not-real",
            base_url="https://example.com/v1",
            timeout=8.0,
            max_retries=0,
        )

    def test_valid_json_returns_standard_result(self):
        self.mock_response(self.valid_payload())

        result = self.adapter.analyze_task(self.task)

        self.assertIsInstance(result, TaskAnalysisResult)
        self.assertTrue(result.title_description_consistent)
        self.assertTrue(result.duration_is_reasonable)
        self.assertEqual(result.suggested_duration_minutes, 60)
        self.assertFalse(result.needs_review)

    def test_request_uses_structured_json_schema(self):
        self.mock_response(self.valid_payload())

        self.adapter.analyze_task(self.task)

        self.create_response.assert_called_once()

        kwargs = self.create_response.call_args.kwargs
        self.assertEqual(kwargs["model"], "test-model")
        self.assertFalse(kwargs["store"])

        response_format = kwargs["text"]["format"]

        self.assertEqual(
            response_format["type"],
            "json_schema",
        )
        self.assertTrue(response_format["strict"])

        task_data = json.loads(kwargs["input"])

        self.assertEqual(task_data["title"], self.task.title)
        self.assertEqual(
            task_data["description"],
            self.task.description,
        )
        self.assertEqual(
            task_data["estimated_duration_minutes"],
            60,
        )

    def test_title_description_mismatch_needs_review(self):
        self.mock_response(
            self.valid_payload(
                title_description_consistent=False
            )
        )

        result = self.adapter.analyze_task(self.task)

        self.assertTrue(result.needs_review)

    def test_unreasonable_duration_needs_review(self):
        self.mock_response(
            self.valid_payload(
                duration_is_reasonable=False,
                suggested_duration_minutes=120,
            )
        )

        result = self.adapter.analyze_task(self.task)

        self.assertTrue(result.needs_review)
        self.assertEqual(
            result.suggested_duration_minutes,
            120,
        )

    def test_unknown_values_are_supported(self):
        self.mock_response(
            self.valid_payload(
                title_description_consistent=None,
                duration_is_reasonable=None,
                suggested_duration_minutes=None,
            )
        )

        result = self.adapter.analyze_task(self.task)

        self.assertTrue(result.needs_review)
        self.assertIsNone(result.suggested_duration_minutes)

    def test_invalid_json_raises_adapter_error(self):
        self.create_response.return_value = Mock(
            status="completed",
            output_text="invalid json",
        )

        with self.assertRaises(AIAdapterError):
            self.adapter.analyze_task(self.task)

    def test_empty_response_raises_adapter_error(self):
        for output in ("", None):
            with self.subTest(output=output):
                self.create_response.return_value = Mock(
                    status="completed",
                    output_text=output,
                )

                with self.assertRaises(AIAdapterError):
                    self.adapter.analyze_task(self.task)

    def test_incomplete_response_raises_adapter_error(self):
        self.create_response.return_value = Mock(
            status="incomplete",
            output_text=json.dumps(self.valid_payload()),
        )

        with self.assertRaises(AIAdapterError):
            self.adapter.analyze_task(self.task)

    def test_missing_fields_raise_adapter_error(self):
        for field in self.valid_payload():
            with self.subTest(field=field):
                payload = self.valid_payload()
                del payload[field]

                self.mock_response(payload)

                with self.assertRaises(AIAdapterError):
                    self.adapter.analyze_task(self.task)

    def test_unexpected_fields_raise_adapter_error(self):
        self.mock_response(
            self.valid_payload(unexpected_field="invalid")
        )

        with self.assertRaises(AIAdapterError):
            self.adapter.analyze_task(self.task)

    def test_non_object_json_raises_adapter_error(self):
        for payload in (None, [], "text", 123):
            with self.subTest(payload=payload):
                self.mock_response(payload)

                with self.assertRaises(AIAdapterError):
                    self.adapter.analyze_task(self.task)

    def test_invalid_boolean_values_raise_adapter_error(self):
        for field in (
            "title_description_consistent",
            "duration_is_reasonable",
        ):
            for value in ("true", "false", 1, 0, []):
                with self.subTest(field=field, value=value):
                    self.mock_response(
                        self.valid_payload(**{field: value})
                    )

                    with self.assertRaises(AIAdapterError):
                        self.adapter.analyze_task(self.task)

    def test_invalid_duration_values_raise_adapter_error(self):
        for duration in (
            -1, 0, 301, 1000, True, 60.5, "60"
        ):
            with self.subTest(duration=duration):
                self.mock_response(
                    self.valid_payload(
                        suggested_duration_minutes=duration
                    )
                )

                with self.assertRaises(AIAdapterError):
                    self.adapter.analyze_task(self.task)

    def test_valid_duration_boundaries_are_accepted(self):
        for duration in (1, 300):
            with self.subTest(duration=duration):
                self.mock_response(
                    self.valid_payload(
                        suggested_duration_minutes=duration
                    )
                )

                result = self.adapter.analyze_task(self.task)

                self.assertEqual(
                    result.suggested_duration_minutes,
                    duration,
                )

    def test_invalid_reason_raises_adapter_error(self):
        for reason in ("", "   ", None, 123, "a" * 1001):
            with self.subTest(reason=reason):
                self.mock_response(
                    self.valid_payload(reason=reason)
                )

                with self.assertRaises(AIAdapterError):
                    self.adapter.analyze_task(self.task)

    def test_provider_error_is_converted_to_adapter_error(self):
        self.create_response.side_effect = OpenAIError(
            "Sensitive provider error details"
        )

        with self.assertRaises(AIAdapterError) as context:
            self.adapter.analyze_task(self.task)

        self.assertNotIn(
            "Sensitive provider error details",
            str(context.exception),
        )

    
    def test_timeout_is_converted_to_adapter_error(self):
        request = Mock(headers={})

        self.create_response.side_effect = APITimeoutError(
            request=request
        )

        with self.assertRaises(AIAdapterError) as context:
            self.adapter.analyze_task(self.task)

        self.assertEqual(
            str(context.exception),
            "AvalAI service is unavailable.",
        )

        self.create_response.assert_called_once()
