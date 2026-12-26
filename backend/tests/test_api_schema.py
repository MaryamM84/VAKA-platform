"""Smoke tests for the generated OpenAPI schema and API documentation."""

from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase


class APISchemaTests(APITestCase):
    def test_openapi_schema_is_available(self):
        response = self.client.get(reverse("schema"), {"format": "json"})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        schema = response.json()
        self.assertIn("/api/tasks/", schema["paths"])
        self.assertIn("/api/task-categories/", schema["paths"])
        self.assertIn("/api/skills/", schema["paths"])
        self.assertIn("/api/profile/me/", schema["paths"])
        self.assertIn("/api/profile/me/avatar/", schema["paths"])
        self.assertIn("/api/profiles/{profile_id}/", schema["paths"])
        self.assertIn("/api/profile/me/skills/", schema["paths"])
        self.assertIn("/api/profile/me/skills/{worker_skill_id}/", schema["paths"])
        self.assertIn("/api/profile/me/preferences/", schema["paths"])
        self.assertIn("/api/profile/me/service-area/", schema["paths"])
        self.assertIn("/api/profile/me/availability/",schema["paths"],)
        self.assertIn("/api/profile/me/availability/{availability_id}/",schema["paths"],)
        self.assertIn("/api/auth/captcha/", schema["paths"])
        self.assertIn("/api/auth/captcha/verify/", schema["paths"])

    def test_captcha_protected_endpoints_document_the_proof_header(self):
        response = self.client.get(reverse("schema"), {"format": "json"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        paths = response.json()["paths"]

        protected = (
            "/api/auth/register/",
            "/api/auth/login/password/",
            "/api/auth/login/otp/send/",
            "/api/auth/otp/resend/",
        )
        for path in protected:
            with self.subTest(path=path):
                parameters = paths[path]["post"].get("parameters", [])
                proof = next(
                    (
                        item for item in parameters
                        if item.get("name") == "X-Captcha-Token"
                        and item.get("in") == "header"
                    ),
                    None,
                )
                self.assertIsNotNone(proof)
                self.assertTrue(proof.get("required"))

    def test_task_and_bid_submission_do_not_document_captcha_header(self):
        response = self.client.get(reverse("schema"), {"format": "json"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        paths = response.json()["paths"]

        for path in ("/api/tasks/", "/api/offers/bids/"):
            with self.subTest(path=path):
                parameters = paths[path]["post"].get("parameters", [])
                self.assertFalse(
                    any(
                        item.get("name") == "X-Captcha-Token"
                        and item.get("in") == "header"
                        for item in parameters
                    )
                )

    def test_rating_and_review_apis_are_documented(self):
        response = self.client.get(reverse("schema"), {"format": "json"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        schema = response.json()
        paths = schema["paths"]

        self.assertIn("post", paths["/api/tasks/{task_id}/ratings/"])
        self.assertIn("get", paths["/api/tasks/{task_id}/rating-eligibility/"])
        self.assertIn("get", paths["/api/users/{user_id}/reviews/"])

        # Keep the other Sprint 5 APIs in the generated OpenAPI contract too.
        for path in (
            "/api/tasks/ai-consistency/",
            "/api/tasks/price-suggestion/",
            "/api/discovery/recommendations/",
        ):
            with self.subTest(path=path):
                self.assertIn(path, paths)

        schemas = schema["components"]["schemas"]
        for name in (
            "RatingInputRequest",
            "RatingRead",
            "RatingEligibility",
            "RatingListResponse",
        ):
            self.assertIn(name, schemas)

    def test_google_recaptcha_and_local_fallback_contract_are_documented(self):
        response = self.client.get(reverse("schema"), {"format": "json"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        schema = response.json()
        paths = schema["paths"]
        components = schema["components"]["schemas"]

        def request_schema(path):
            body = paths[path]["post"]["requestBody"]
            schema_ref = body["content"]["application/json"]["schema"]["$ref"]
            return components[schema_ref.rsplit("/", 1)[-1]]

        challenge_request = request_schema("/api/auth/captcha/")
        self.assertIn("action", challenge_request["properties"])
        self.assertIn("provider", challenge_request["properties"])
        self.assertNotIn("audio", challenge_request["properties"])
        action_ref = challenge_request["properties"]["action"]["$ref"]
        action_enum = components[action_ref.rsplit("/", 1)[-1]]["enum"]
        self.assertEqual(action_enum, ["register", "password", "otp", "resend"])

        challenge_response = paths["/api/auth/captcha/"]["post"]["responses"]["200"]
        challenge_ref = challenge_response["content"]["application/json"]["schema"]["$ref"]
        challenge_schema = components[challenge_ref.rsplit("/", 1)[-1]]
        for field in ("provider", "action", "challenge", "site_key", "fallback_available"):
            self.assertIn(field, challenge_schema["properties"])

        kind_enum = components["KindEnum"]["enum"]
        for kind in ("bike", "light", "package", "laptop", "van"):
            with self.subTest(kind=kind):
                self.assertIn(kind, kind_enum)

        verify_request = request_schema("/api/auth/captcha/verify/")
        for field in ("provider", "action", "token", "challenge", "answer"):
            self.assertIn(field, verify_request["properties"])

        verify_response = paths["/api/auth/captcha/verify/"]["post"]["responses"]["200"]
        response_ref = verify_response["content"]["application/json"]["schema"]["$ref"]
        response_schema = components[response_ref.rsplit("/", 1)[-1]]
        for field in ("token", "expires_in", "provider"):
            self.assertIn(field, response_schema["properties"])
    def test_notification_apis_match_frontend_contract(self):
        response = self.client.get(reverse("schema"), {"format": "json"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        paths = response.json()["paths"]

        self.assertIn("get", paths["/api/notifications/"])
        self.assertIn("get", paths["/api/notifications/unread-count/"])
        self.assertIn(
            "patch",
            paths["/api/notifications/{notification_id}/read/"],
        )
        self.assertIn("post", paths["/api/notifications/read-all/"])

        list_parameters = paths["/api/notifications/"]["get"]["parameters"]
        self.assertTrue(any(
            item.get("name") == "is_read" and item.get("in") == "query"
            for item in list_parameters
        ))
        self.assertTrue(any(
            item.get("name") == "type" and item.get("in") == "query"
            for item in list_parameters
        ))

        schemas = response.json()["components"]["schemas"]

        def resolve_schema(operation, response_code="200"):
            schema = (
                operation["responses"][response_code]["content"]
                ["application/json"]["schema"]
            )
            if "$ref" in schema:
                name = schema["$ref"].rsplit("/", 1)[-1]
                self.assertIn(name, schemas)
                return schemas[name]
            return schema

        list_schema = resolve_schema(paths["/api/notifications/"]["get"])
        self.assertIn("unread_count", list_schema["properties"])
        self.assertIn("results", list_schema["properties"])
        item_schema = list_schema["properties"]["results"]["items"]
        if "$ref" in item_schema:
            item_schema = schemas[item_schema["$ref"].rsplit("/", 1)[-1]]
        for field in (
            "notification_id", "type", "is_read", "requires_action",
            "entity_type", "entity_id", "metadata", "created_at", "read_at",
        ):
            self.assertIn(field, item_schema["properties"])

        unread_schema = resolve_schema(
            paths["/api/notifications/unread-count/"]["get"],
        )
        self.assertIn("unread_count", unread_schema["properties"])

        read_schema = resolve_schema(
            paths["/api/notifications/{notification_id}/read/"]["patch"],
        )
        for field in ("notification_id", "is_read", "read_at", "unread_count"):
            self.assertIn(field, read_schema["properties"])

        read_all_schema = resolve_schema(
            paths["/api/notifications/read-all/"]["post"],
        )
        self.assertIn("updated_count", read_all_schema["properties"])
        self.assertIn("unread_count", read_all_schema["properties"])

    def test_swagger_ui_is_available(self):
        response = self.client.get(reverse("swagger-ui"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertContains(response, "swagger-ui")

    def test_worker_coverage_and_statistics_are_documented(self):
        response = self.client.get(reverse("schema"), {"format": "json"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        paths = response.json()["paths"]
        for path in (
            "/api/profile/me/statistics/",
            "/api/profile/me/service-area/neighborhoods/",
            "/api/profile/me/service-area/neighborhoods/{neighborhood_id}/",
        ):
            with self.subTest(path=path):
                self.assertIn(path, paths)
    def test_frontend_gap_endpoints_are_documented(self):
        response = self.client.get(
            reverse("schema"),
            {"format": "json"},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        paths = response.json()["paths"]

        expected_paths = [
            "/api/offers/bids/",
            "/api/offers/employer/bids/{bid_id}/accept/",
            "/api/offers/employer/bids/{bid_id}/reject/",
            "/api/tasks/{task_id}/",
            "/api/tasks/{task_id}/cancel/",
            "/api/profile/me/",
            "/api/profile/me/avatar/",
            "/api/profiles/{profile_id}/",
        ]

        for path in expected_paths:
            with self.subTest(path=path):
                self.assertIn(path, paths)

        self.assertIn(
            "patch",
            paths["/api/tasks/{task_id}/"],
        )

        self.assertIn(
            "post",
            paths["/api/tasks/{task_id}/cancel/"],
        )

        self.assertIn(
            "post",
            paths[
                "/api/offers/employer/bids/{bid_id}/accept/"
            ],
        )

        self.assertIn(
            "post",
            paths[
                "/api/offers/employer/bids/{bid_id}/reject/"
            ],
        )

    def test_split_commission_and_delivery_approval_are_documented(self):
        response = self.client.get(reverse("schema"), {"format": "json"})
        self.assertEqual(response.status_code, 200)
        schema = response.json()
        self.assertIn("post", schema["paths"]["/api/employer/tasks/{task_id}/approve-delivery/"])
        for name in ("AssignmentPreviewReservation", "BidAssignmentResponse"):
            props = schema["components"]["schemas"][name]["properties"]
            for field in ("employer_fee_rate_bps", "employer_fee_amount", "platform_fee_amount", "net_worker_labor_amount", "total_platform_fee_amount"):
                self.assertIn(field, props)

    def test_wallet_summary_documents_integer_balance_breakdown(self):
        response = self.client.get(reverse("schema"), {"format": "json"})
        self.assertEqual(response.status_code, 200)
        properties = response.json()["components"]["schemas"]["WalletSummary"]["properties"]
        for name in (
            "reserved_labor_amount", "reserved_disputed_amount", "reserved_expense_amount", "reserved_employer_fee_amount",
            "reserved_task_budget", "reserved_unclassified_amount", "balance_excluding_reserved_employer_fee",
        ):
            self.assertEqual(properties[name]["type"], "integer", name)


    def test_delivery_dispute_and_strategy_settlement_apis_are_documented(self):
        response = self.client.get(reverse("schema"), {"format": "json"})
        self.assertEqual(response.status_code, 200)
        schema = response.json()
        paths = schema["paths"]
        expected = {
            "/api/disputes/mine/": ("get",),
            "/api/employer/tasks/{task_id}/delivery/": ("get",),
            "/api/tasks/{task_id}/disputes/": ("get", "post"),
            "/api/tasks/{task_id}/disputes/{dispute_id}/": ("get",),
            "/api/tasks/{task_id}/disputes/{dispute_id}/evidence/": ("post",),
            "/api/tasks/{task_id}/disputes/{dispute_id}/evidence/{evidence_id}/": ("get",),
            "/api/arbiter/disputes/": ("get",),
            "/api/arbiter/disputes/{dispute_id}/": ("get",),
            "/api/arbiter/disputes/{dispute_id}/start-review/": ("post",),
            "/api/arbiter/disputes/{dispute_id}/decision/": ("post",),
            "/api/arbiter/disputes/{dispute_id}/close/": ("post",),
        }
        for path, methods in expected.items():
            with self.subTest(path=path):
                self.assertIn(path, paths)
                for method in methods:
                    self.assertIn(method, paths[path])

        decision_parameters = paths[
            "/api/arbiter/disputes/{dispute_id}/decision/"
        ]["post"]["parameters"]
        self.assertTrue(any(
            item["name"] == "Idempotency-Key"
            and item["in"] == "header"
            and item.get("required") is True
            for item in decision_parameters
        ))
