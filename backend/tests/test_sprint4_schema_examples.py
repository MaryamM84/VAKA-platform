"""Regression tests for the Sprint 4 documentation contract."""
from django.urls import reverse
from rest_framework.test import APITestCase

from config.sprint4_schema import OPERATIONS, DOWNLOADS, DECISIONS, T, M, A, C


class Sprint4SchemaExamplesTests(APITestCase):
    def test_examples_are_published_by_live_schema(self):
        response = self.client.get(reverse("schema"), {"format": "json"})
        self.assertEqual(response.status_code, 200)
        paths = response.json()["paths"]
        for (path, method), (requests, status, responses) in OPERATIONS.items():
            with self.subTest(path=path, method=method):
                operation = paths[path][method]
                for media, examples in requests.items():
                    published = operation["requestBody"]["content"][media]["examples"]
                    for key, example in examples.items():
                        self.assertEqual(published[key]["value"], example["value"])
                if method == "post" and not requests:
                    self.assertNotIn("requestBody", operation)
                published = operation["responses"][status]["content"]["application/json"]["examples"]
                for key, example in responses.items():
                    self.assertEqual(published[key]["value"], example["value"])
        for path, media_types in DOWNLOADS.items():
            for media in media_types:
                self.assertEqual(paths[path]["get"]["responses"]["200"]["content"][media]["schema"]["format"], "binary")
        for path in (M + "approve-delivery/", A + "decision/", C + "approve/"):
            self.assertTrue(any(p["name"] == "Idempotency-Key" and p["in"] == "header" and p["required"] for p in paths[path]["post"]["parameters"]))
        expense_schema = paths[T + "expense-claims/"]["get"]["responses"]["200"]["content"]["application/json"]["schema"]
        self.assertEqual(expense_schema["type"], "object")
        self.assertIn("results", expense_schema["properties"])

    def test_decision_examples_reconcile(self):
        requests, _, responses = OPERATIONS[(A + "decision/", "post")]
        for name, request in DECISIONS.items():
            response = responses[name]["value"]
            self.assertEqual(response["release_amount"] + response["refund_amount"], response["held_amount"])
            if name != "PartialSettlement":
                self.assertNotIn("release_amount", request)
                self.assertNotIn("refund_amount", request)
