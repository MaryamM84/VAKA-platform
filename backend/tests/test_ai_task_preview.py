"""Integration tests for the non-mutating AT-01 preview endpoint."""

from unittest.mock import patch

from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import Role
from ai.adapters.base import TaskAnalysisResult
from ai.adapters.mock import MockAIAdapter
from tasks.choices import TaskStatus
from tasks.models import Task

from tests.test_tasks_api import APITestDataMixin


class AITaskConsistencyPreviewTests(APITestDataMixin, APITestCase):
    def setUp(self):
        self.employer_role = Role.objects.get_or_create(
            code="EMPLOYER", defaults={"name": "Employer"}
        )[0]
        self.employer = self.make_employer()
        self.category = self.make_category()
        self.client.force_authenticate(user=self.employer)
        self.url = reverse("task-ai-consistency-preview")
        self.payload = {
            "title": "Repair a kitchen cabinet",
            "description": "Repair the damaged door and hinges.",
            "estimated_duration_minutes": 90,
        }

        patcher = patch("ai.services.task_consistency.get_ai_adapter")
        self.mock_factory = patcher.start()
        self.addCleanup(patcher.stop)
        self.mock_factory.return_value = MockAIAdapter()

    def post_preview(self, **overrides):
        return self.client.post(
            self.url, {**self.payload, **overrides}, format="json"
        )

    def test_consistent_preview_does_not_create_task(self):
        response = self.post_preview()

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["status"], "consistent")
        self.assertTrue(response.data["ai_available"])
        self.assertTrue(response.data["is_advisory"])
        self.assertFalse(response.data["needs_review"])
        self.assertEqual(Task.objects.count(), 0)
        self.mock_factory.assert_called_once_with()

    def test_inconsistent_preview_returns_warning_without_saving(self):
        self.mock_factory.return_value = MockAIAdapter(
            result=TaskAnalysisResult(
                title_description_consistent=True,
                duration_is_reasonable=False,
                suggested_duration_minutes=120,
                reason="Simulated unreasonable duration.",
            )
        )

        response = self.post_preview(estimated_duration_minutes=5)

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["status"], "needs_review")
        self.assertTrue(response.data["needs_review"])
        self.assertEqual(response.data["suggested_duration_minutes"], 120)
        self.assertEqual(Task.objects.count(), 0)

    def test_outage_returns_unavailable_without_saving(self):
        self.mock_factory.return_value = MockAIAdapter(should_fail=True)

        response = self.post_preview()

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["status"], "unavailable")
        self.assertFalse(response.data["ai_available"])
        self.assertIsNone(response.data["suggested_duration_minutes"])
        self.assertIsNone(response.data["reason"])
        self.assertEqual(Task.objects.count(), 0)

    def test_invalid_duration_is_rejected_without_ai(self):
        for duration in (0, 301):
            with self.subTest(duration=duration):
                response = self.post_preview(estimated_duration_minutes=duration)
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        self.mock_factory.assert_not_called()
        self.assertEqual(Task.objects.count(), 0)

    def test_valid_duration_boundaries_are_accepted(self):
        for duration in (1, 300):
            with self.subTest(duration=duration):
                response = self.post_preview(estimated_duration_minutes=duration)
                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertEqual(response.data["suggested_duration_minutes"], duration)

        self.assertEqual(self.mock_factory.call_count, 2)
        self.assertEqual(Task.objects.count(), 0)

    def test_missing_fields_are_rejected_without_ai(self):
        for field in self.payload:
            with self.subTest(field=field):
                payload = self.payload.copy()
                del payload[field]
                response = self.client.post(self.url, payload, format="json")
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        self.mock_factory.assert_not_called()

    def test_blank_text_is_rejected_without_ai(self):
        for field in ("title", "description"):
            with self.subTest(field=field):
                response = self.post_preview(**{field: "   "})
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        self.mock_factory.assert_not_called()

    def test_unexpected_fields_are_rejected_without_ai(self):
        response = self.post_preview(status="OPEN")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.mock_factory.assert_not_called()
        self.assertEqual(Task.objects.count(), 0)

    def test_anonymous_user_cannot_trigger_preview(self):
        self.client.force_authenticate(user=None)

        response = self.post_preview()

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.mock_factory.assert_not_called()

    def test_non_employer_cannot_trigger_preview(self):
        user = self.make_user("09120000002")
        self.client.force_authenticate(user=user)

        response = self.post_preview()

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.mock_factory.assert_not_called()

    def test_preview_does_not_modify_existing_draft(self):
        created = self.client.post(
            reverse("task-list-create"), self.valid_task_payload(), format="json"
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, created.data)
        task = Task.objects.get()
        original = (task.title, task.description, task.estimated_duration_minutes)
        self.mock_factory.reset_mock()

        response = self.post_preview(title="Different title", estimated_duration_minutes=10)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        task.refresh_from_db()
        self.assertEqual(Task.objects.count(), 1)
        self.assertEqual(task.status, TaskStatus.DRAFT)
        self.assertEqual(
            (task.title, task.description, task.estimated_duration_minutes), original
        )
        self.mock_factory.assert_called_once_with()

    @patch("tasks.ai_preview.TaskConsistencyPreviewThrottle.rate", "2/min")
    def test_preview_rate_limit_prevents_extra_ai_call(self):
        for _ in range(2):
            response = self.post_preview()
            self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

        response = self.post_preview()

        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(self.mock_factory.call_count, 2)
        self.assertEqual(Task.objects.count(), 0)
