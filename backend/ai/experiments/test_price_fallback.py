
import unittest
import io
import json

from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest.mock import patch

from openai import OpenAIError

import test_price_suggestion as price


class PriceFallbackTests(unittest.TestCase):

    def test_api_failure(self):
        with patch.object(
            price.client.responses,
            "create",
            side_effect=OpenAIError(
                "Simulated API failure"
            )
        ):
            output = io.StringIO()

            with redirect_stdout(output):
                result = price.main()

            self.assertEqual(result, 1)

            self.assertIn(
                "Manual price entry remains available.",
                output.getvalue()
            )

    def test_missing_historical_data(self):
        with patch.object(
            price, "similar_tasks", []
        ):
            with patch.object(
                price.client.responses, "create"
            ) as api:
                output = io.StringIO()

                with redirect_stdout(output):
                    result = price.main()

                self.assertEqual(result, 1)
                api.assert_not_called()

                self.assertIn(
                    "Manual price entry remains available.",
                    output.getvalue()
                )

    def test_invalid_json(self):
        response = SimpleNamespace(
            status="completed",
            output_text="Invalid JSON",
            usage=None
        )

        with patch.object(
            price.client.responses,
            "create",
            return_value=response
        ):
            output = io.StringIO()

            with redirect_stdout(output):
                result = price.main()

            self.assertEqual(result, 1)

            self.assertIn(
                "Invalid JSON response",
                output.getvalue()
            )

    def test_invalid_price_range(self):
        invalid_result = {
            "suggested_min_amount": 5000000,
            "suggested_max_amount": 2000000,
            "difficulty_level": 2,
            "currency_code": "IRR",
            "explanation": "Invalid price range"
        }

        response = SimpleNamespace(
            status="completed",
            output_text=json.dumps(invalid_result),
            usage=None
        )

        with patch.object(
            price.client.responses,
            "create",
            return_value=response
        ):
            output = io.StringIO()

            with redirect_stdout(output):
                result = price.main()

            self.assertEqual(result, 1)

            self.assertIn(
                "Invalid price suggestion",
                output.getvalue()
            )

    def test_invalid_task_duration(self):
        with patch.dict(
            price.task,
            {"estimated_duration_minutes": 301}
        ):
            with patch.object(
                price.client.responses, "create"
            ) as api:
                output = io.StringIO()

                with redirect_stdout(output):
                    result = price.main()

                self.assertEqual(result, 1)
                api.assert_not_called()

                self.assertIn(
                    "Invalid task duration",
                    output.getvalue()
                )


if __name__ == "__main__":
    unittest.main(verbosity=2)
