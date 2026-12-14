
"""Unit tests for AI provider selection and configuration."""

from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from ai.adapters.base import AIAdapterError
from ai.adapters.factory import get_ai_adapter
from ai.adapters.mock import MockAIAdapter


class AIAdapterFactoryTests(TestCase):

    def make_config(self, **overrides):
        values = {
            "DEBUG": True,
            "VAKA_AI_PROVIDER": "avalai",
            "AVALAI_API_KEY": "test-key-not-real",
            "AVALAI_BASE_URL": "https://example.com/v1",
            "AVALAI_MODEL": "test-model",
            "AVALAI_TIMEOUT_SECONDS": 8,
        }

        values.update(overrides)

        return SimpleNamespace(**values)

    def test_factory_returns_mock_adapter(self):
        config = self.make_config(
            VAKA_AI_PROVIDER="mock"
        )

        self.assertIsInstance(
            get_ai_adapter(config),
            MockAIAdapter,
        )

    def test_factory_normalizes_provider_name(self):
        config = self.make_config(
            VAKA_AI_PROVIDER=" MOCK "
        )

        self.assertIsInstance(
            get_ai_adapter(config),
            MockAIAdapter,
        )

    def test_mock_is_rejected_when_debug_is_false(self):
        config = self.make_config(
            VAKA_AI_PROVIDER="mock", DEBUG=False
        )

        with self.assertRaises(AIAdapterError):
            get_ai_adapter(config)

    def test_mock_is_rejected_without_explicit_debug_setting(self):
        config = SimpleNamespace(VAKA_AI_PROVIDER="mock")

        with self.assertRaises(AIAdapterError):
            get_ai_adapter(config)

    def test_disabled_provider_raises_adapter_error(self):
        config = self.make_config(
            VAKA_AI_PROVIDER="disabled"
        )

        with self.assertRaises(AIAdapterError):
            get_ai_adapter(config)

    def test_missing_provider_defaults_to_disabled(self):
        with self.assertRaises(AIAdapterError):
            get_ai_adapter(SimpleNamespace())

    def test_unsupported_provider_raises_adapter_error(self):
        config = self.make_config(
            VAKA_AI_PROVIDER="unknown"
        )

        with self.assertRaises(AIAdapterError):
            get_ai_adapter(config)

    def test_missing_configuration_raises_adapter_error(self):
        required_fields = (
            "AVALAI_API_KEY",
            "AVALAI_BASE_URL",
            "AVALAI_MODEL",
        )

        for field in required_fields:
            with self.subTest(field=field):
                config = self.make_config(
                    **{field: ""}
                )

                with self.assertRaises(AIAdapterError):
                    get_ai_adapter(config)

    def test_invalid_timeout_raises_adapter_error(self):
        invalid_values = (
            0,
            -1,
            31,
            "invalid",
            None,
            float("nan"),
            float("inf"),
        )

        for timeout in invalid_values:
            with self.subTest(timeout=timeout):
                config = self.make_config(
                    AVALAI_TIMEOUT_SECONDS=timeout
                )

                with self.assertRaises(AIAdapterError):
                    get_ai_adapter(config)

    @patch("ai.adapters.avalai.AvalAIAdapter")
    def test_factory_creates_configured_avalai_adapter(
        self,
        mock_adapter,
    ):
        config = self.make_config()

        result = get_ai_adapter(config)

        mock_adapter.assert_called_once_with(
            api_key="test-key-not-real",
            base_url="https://example.com/v1",
            model="test-model",
            timeout=8.0,
        )

        self.assertIs(result, mock_adapter.return_value)

    @patch("ai.adapters.avalai.AvalAIAdapter")
    def test_factory_accepts_numeric_string_timeout(
        self,
        mock_adapter,
    ):
        config = self.make_config(
            AVALAI_TIMEOUT_SECONDS="5.5"
        )

        get_ai_adapter(config)

        self.assertEqual(
            mock_adapter.call_args.kwargs["timeout"],
            5.5,
        )
